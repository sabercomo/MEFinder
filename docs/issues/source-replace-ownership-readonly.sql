-- MEFinder ownership diagnostics for a consistent COPY of the core schema.
-- Open with sqlite3 -readonly. Findings are candidates, not repair instructions.
-- The legacy first five/six columns are retained; five-column rows gain NULL.
-- Unknown owners and ownerless cycles remain compatible, not proven foreign.
PRAGMA query_only=ON;
BEGIN;

WITH RECURSIVE
raw_records(tab, id, typed_owner, typed_volume, typed_work, typed_paragraph, raw) AS NOT MATERIALIZED (
  SELECT 'source_files', source_file_id, source_file_id, NULL, NULL, NULL, payload_json FROM source_files
  UNION ALL SELECT 'volumes', volume_id, source_file_id, volume_id, NULL, NULL, payload_json FROM volumes
  UNION ALL SELECT 'works', work_id, NULL, volume_id, work_id, NULL, payload_json FROM works
  UNION ALL SELECT 'paragraphs', paragraph_id, source_file_id, volume_id, work_id, paragraph_id, payload_json FROM paragraphs
  UNION ALL SELECT 'toc_entries', CAST(row_id AS TEXT), NULL, volume_id, work_id, NULL, payload_json FROM toc_entries
  UNION ALL SELECT 'page_anchors', CAST(row_id AS TEXT), NULL, NULL, NULL, paragraph_id, payload_json FROM page_anchors
  UNION ALL SELECT 'pdf_pages', CAST(row_id AS TEXT), source_file_id, NULL, NULL, NULL, payload_json FROM pdf_pages
  UNION ALL SELECT 'pdf_page_mappings', CAST(row_id AS TEXT), source_file_id, NULL, NULL, NULL, payload_json FROM pdf_page_mappings
  UNION ALL SELECT 'pdf_import_runs', CAST(row_id AS TEXT), source_file_id, NULL, NULL, NULL, payload_json FROM pdf_import_runs
  UNION ALL SELECT 'audit_issues', CAST(row_id AS TEXT), source_file_id, NULL, NULL, NULL, payload_json FROM audit_issues
), records AS MATERIALIZED (
  -- Retain only catalog fields and a JSON type marker, not the full payload.
  SELECT tab,id,typed_owner,typed_volume,typed_work,typed_paragraph,
    CASE WHEN raw IS NOT NULL AND json_valid(raw) THEN json_type(raw) ELSE '' END AS raw_type
  FROM raw_records
), json_members AS MATERIALIZED (
  SELECT r.tab, r.id, e.key AS field, COUNT(*) AS n, MAX(e.type) AS kind, MAX(e.value) AS value,
    CASE e.key WHEN 'source_file_id' THEN r.typed_owner WHEN 'volume_id' THEN r.typed_volume
      WHEN 'work_id' THEN r.typed_work WHEN 'paragraph_id' THEN r.typed_paragraph END AS typed_value,
    MAX(CASE
      -- Overflowing integers are surfaced as REAL by json_each but retain
      -- their exact token in multi-path extraction. Use the original key path
      -- (including escapes) for SQLite versions that compare keys verbatim.
      WHEN (e.type='integer' AND typeof(e.value)='real')
        OR (e.type='text' AND instr(r.raw, '\u0000')>0)
      THEN json_extract(r.raw, e.fullkey, e.fullkey)
    END) AS pair
  FROM raw_records r CROSS JOIN json_each(
    CASE WHEN json_valid(r.raw) THEN CASE WHEN json_type(r.raw)='object' THEN r.raw ELSE '{}' END
      ELSE '{}' END
  ) e
  WHERE e.key='source_file_id'
    OR (e.key='volume_id' AND r.tab IN ('volumes','works','paragraphs','toc_entries','page_anchors'))
    OR (e.key='work_id' AND r.tab IN ('works','paragraphs','toc_entries','page_anchors'))
    OR (e.key='paragraph_id' AND r.tab IN ('paragraphs','page_anchors'))
    OR (e.key='parent_work_id' AND r.tab='works')
    OR (e.key IN ('start_paragraph_id','end_paragraph_id') AND r.tab='page_anchors')
  GROUP BY r.tab,r.id,e.key
  -- Typed values already participate downstream. For a single identical
  -- copy, retain only evidence otherwise needed to explain a finding. Never
  -- prune anchor aliases, duplicates, invalid values or untrusted decodes.
  HAVING CASE WHEN n=1 AND pair IS NULL AND kind IN ('text','integer')
    AND r.tab<>'page_anchors' AND typeof(typed_value) IN ('text','integer')
    AND CAST(typed_value AS TEXT)=CAST(MAX(e.value) AS TEXT)
    AND (e.key<>'source_file_id' OR EXISTS(
      SELECT 1 FROM source_files s WHERE s.source_file_id=r.typed_owner
    )) THEN 0 ELSE 1 END
), unique_members AS NOT MATERIALIZED (
  SELECT * FROM json_members WHERE n=1
), text_parts(tab,id,field,tail,decoded) AS (
  -- Older JSON1 truncates decoded text at NUL. Keep the quoted token only
  -- for rows with a potential NUL. Turn escaped backslashes into \u005c
  -- before splitting so literal "\\u0000" is not mistaken for a NUL escape.
  SELECT tab,id,field,replace(substr(pair, 3, (length(pair)-3)/2-2), '\\', '\u005c'), ''
    FROM unique_members WHERE kind='text' AND pair IS NOT NULL
  UNION ALL
  SELECT tab,id,field,substr(tail,instr(tail,'\u0000')+6),
    decoded || json_extract('"'||substr(tail,1,instr(tail,'\u0000')-1)||'"','$') || char(0)
  FROM text_parts WHERE instr(tail,'\u0000')>0
), text_ids AS (
  SELECT tab,id,field,decoded || json_extract('"'||tail||'"','$') AS value
  FROM text_parts WHERE instr(tail,'\u0000')=0
), payload_ids(tab, id, field, value) AS (
  SELECT tab,id,field,CAST(value AS TEXT) FROM unique_members
    WHERE kind IN ('text','integer') AND pair IS NULL AND value<>''
  UNION ALL SELECT tab,id,field,substr(pair, 2, (length(pair)-3)/2)
    FROM unique_members WHERE kind='integer' AND pair IS NOT NULL
  UNION ALL SELECT tab,id,field,value FROM text_ids WHERE value<>''
  -- NULL/empty are unknown. Invalid and duplicate fields are reported below
  -- and never coerced into a seemingly valid owner or reference.
), source_owners(tab,id,owner) AS (
  SELECT tab,id,CAST(typed_owner AS TEXT) FROM records
    WHERE typeof(typed_owner) IN ('text','integer') AND typed_owner<>''
  UNION SELECT tab,id,value FROM payload_ids WHERE field='source_file_id'
), volume_refs(tab,id,volume_id) AS (
  SELECT tab,id,CAST(typed_volume AS TEXT) FROM records WHERE tab IN ('works','paragraphs','toc_entries')
    AND typeof(typed_volume) IN ('text','integer') AND typed_volume<>''
  UNION SELECT tab,id,value FROM payload_ids WHERE field='volume_id'
    AND tab IN ('works','paragraphs','toc_entries','page_anchors')
), work_refs(tab,id,work_id) AS (
  SELECT tab,id,CAST(typed_work AS TEXT) FROM records WHERE tab IN ('paragraphs','toc_entries')
    AND typeof(typed_work) IN ('text','integer') AND typed_work<>''
  UNION SELECT tab,id,value FROM payload_ids WHERE field='work_id'
    AND tab IN ('paragraphs','toc_entries','page_anchors')
), volume_owners(volume_id,owner) AS (
  SELECT id,owner FROM source_owners WHERE tab='volumes'
), work_parents(work_id,parent_id) AS (
  SELECT id,value FROM payload_ids WHERE tab='works' AND field='parent_work_id'
), work_direct(work_id,owner) AS (
  SELECT id,owner FROM source_owners WHERE tab='works'
  UNION SELECT r.id,v.owner FROM volume_refs r JOIN volume_owners v ON v.volume_id=r.volume_id
    WHERE r.tab='works'
), work_owners(work_id,owner) AS (
  SELECT work_id,owner FROM work_direct
  UNION
  -- Propagate distinct owners to children. UNION bounds the state to
  -- (work_id,owner) pairs, terminates cycles and needs no depth/string guard.
  SELECT p.work_id,o.owner FROM work_parents p JOIN work_owners o ON o.work_id=p.parent_id
), anchor_values AS (
  SELECT r.id,r.typed_paragraph,
    MAX(CASE WHEN p.field='start_paragraph_id' THEN p.value END) AS start_id,
    MAX(CASE WHEN p.field='end_paragraph_id' THEN p.value END) AS end_id,
    MAX(CASE WHEN p.field='paragraph_id' THEN p.value END) AS alias_id
  FROM records r LEFT JOIN payload_ids p ON p.tab=r.tab AND p.id=r.id
  WHERE r.tab='page_anchors' GROUP BY r.id,r.typed_paragraph
), anchor_canonical AS (
  -- Canonical choice is for the alias-conflict message only. Every typed and
  -- JSON endpoint is checked independently in anchor_refs/endpoint_owners.
  SELECT *,COALESCE(start_id,alias_id,NULLIF(typed_paragraph,'')) AS effective_start
  FROM anchor_values
), anchor_refs(anchor_id,field,paragraph_id) AS (
  SELECT id,'paragraph_id',CAST(typed_paragraph AS TEXT) FROM records WHERE tab='page_anchors'
    AND typeof(typed_paragraph) IN ('text','integer') AND typed_paragraph<>''
  UNION SELECT id,field,value FROM payload_ids WHERE tab='page_anchors'
    AND field IN ('paragraph_id','start_paragraph_id','end_paragraph_id')
), anchored_paragraphs AS (
  SELECT DISTINCT paragraph_id FROM anchor_refs
), paragraph_owners(paragraph_id,owner) AS (
  -- Only anchor endpoints need propagated paragraph owners; the usual
  -- paragraph findings already use direct evidence and check their links.
  SELECT s.id,s.owner FROM source_owners s JOIN anchored_paragraphs a ON a.paragraph_id=s.id
    WHERE s.tab='paragraphs'
  UNION SELECT r.id,v.owner FROM volume_refs r JOIN anchored_paragraphs a ON a.paragraph_id=r.id
    JOIN volume_owners v ON v.volume_id=r.volume_id WHERE r.tab='paragraphs'
  UNION SELECT r.id,w.owner FROM work_refs r JOIN anchored_paragraphs a ON a.paragraph_id=r.id
    JOIN work_owners w ON w.work_id=r.work_id WHERE r.tab='paragraphs'
), endpoint_owners(anchor_id,field,paragraph_id,owner) AS (
  SELECT r.anchor_id,r.field,r.paragraph_id,p.owner FROM anchor_refs r
    JOIN paragraph_owners p ON p.paragraph_id=r.paragraph_id
), anchor_owners(anchor_id,owner) AS (
  SELECT id,owner FROM source_owners WHERE tab='page_anchors'
  UNION SELECT e.anchor_id,e.owner FROM endpoint_owners e
    WHERE NOT EXISTS(SELECT 1 FROM source_owners s WHERE s.tab='page_anchors' AND s.id=e.anchor_id)
), direct_records AS (
  SELECT r.*,p.value AS payload_owner FROM records r LEFT JOIN payload_ids p
    ON p.tab=r.tab AND p.id=r.id AND p.field='source_file_id'
  WHERE r.tab IN ('source_files','volumes','paragraphs','pdf_pages','pdf_page_mappings','pdf_import_runs','audit_issues')
), typed_payload_refs AS (
  SELECT p.tab,p.id,p.field,p.value AS payload_value,
    CASE p.field WHEN 'volume_id' THEN r.typed_volume WHEN 'work_id' THEN r.typed_work
                 WHEN 'paragraph_id' THEN r.typed_paragraph END AS typed_value
  FROM payload_ids p JOIN records r ON r.tab=p.tab AND r.id=p.id
  WHERE (p.tab='volumes' AND p.field='volume_id')
     OR (p.tab='works' AND p.field IN ('work_id','volume_id'))
     OR (p.tab='paragraphs' AND p.field IN ('paragraph_id','volume_id','work_id'))
     OR (p.tab='toc_entries' AND p.field IN ('volume_id','work_id'))
), findings(finding,item,ref,owner,related_owner,detail) AS (
  SELECT 'unknown_direct_owner',tab,id,typed_owner,payload_owner,NULL FROM direct_records
    WHERE typed_owner IS NULL OR typed_owner=''
  UNION ALL SELECT 'missing_source',tab,id,typed_owner,payload_owner,NULL FROM direct_records r
    WHERE typed_owner IS NOT NULL AND typed_owner<>''
      AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=r.typed_owner)
  UNION ALL SELECT 'payload_missing_source',tab,id,typed_owner,payload_owner,NULL FROM direct_records r
    WHERE payload_owner IS NOT NULL AND (typed_owner IS NULL OR typed_owner='' OR typed_owner<>payload_owner)
      AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=r.payload_owner)
  UNION ALL SELECT 'typed_payload_owner_conflict',tab,id,typed_owner,payload_owner,NULL FROM direct_records
    WHERE typed_owner IS NOT NULL AND typed_owner<>'' AND payload_owner IS NOT NULL AND typed_owner<>payload_owner
  UNION ALL SELECT 'invalid_payload_json',tab,id,typed_owner,NULL,NULL FROM direct_records WHERE raw_type<>'object'

  UNION ALL SELECT 'paragraph_missing_volume',r.id,s.owner,r.volume_id,NULL,NULL
    FROM volume_refs r LEFT JOIN source_owners s ON s.tab=r.tab AND s.id=r.id
    WHERE r.tab='paragraphs' AND NOT EXISTS(SELECT 1 FROM volumes v WHERE v.volume_id=r.volume_id)
  UNION ALL SELECT 'paragraph_foreign_volume',r.id,s.owner,r.volume_id,v.owner,NULL
    FROM volume_refs r JOIN source_owners s ON s.tab=r.tab AND s.id=r.id
    JOIN volume_owners v ON v.volume_id=r.volume_id WHERE r.tab='paragraphs' AND s.owner<>v.owner
  UNION ALL SELECT 'paragraph_missing_work',r.id,s.owner,r.work_id,NULL,NULL
    FROM work_refs r LEFT JOIN source_owners s ON s.tab=r.tab AND s.id=r.id
    WHERE r.tab='paragraphs' AND NOT EXISTS(SELECT 1 FROM works w WHERE w.work_id=r.work_id)
  UNION ALL SELECT 'paragraph_foreign_work',r.id,s.owner,r.work_id,w.owner,NULL
    FROM work_refs r JOIN source_owners s ON s.tab=r.tab AND s.id=r.id
    JOIN work_owners w ON w.work_id=r.work_id WHERE r.tab='paragraphs' AND s.owner<>w.owner
  UNION ALL SELECT 'paragraph_work_volume_conflict',p.id,s.owner,w.work_id,wv.volume_id,NULL
    FROM volume_refs p JOIN work_refs w ON w.tab=p.tab AND w.id=p.id
    JOIN volume_refs wv ON wv.tab='works' AND wv.id=w.work_id
    LEFT JOIN source_owners s ON s.tab=p.tab AND s.id=p.id
    WHERE p.tab='paragraphs' AND p.volume_id<>wv.volume_id
  UNION ALL SELECT 'paragraph_volume_work_owner_conflict',v.id,w.work_id,vo.owner,wo.owner,NULL
    FROM volume_refs v JOIN work_refs w ON w.tab=v.tab AND w.id=v.id
    JOIN volume_owners vo ON vo.volume_id=v.volume_id JOIN work_owners wo ON wo.work_id=w.work_id
    WHERE v.tab='paragraphs' AND vo.owner<>wo.owner

  UNION ALL SELECT 'work_missing_volume',r.id,r.volume_id,o.owner,p.owner,NULL
    FROM volume_refs r LEFT JOIN work_owners o ON o.work_id=r.id
    LEFT JOIN source_owners p ON p.tab=r.tab AND p.id=r.id
    WHERE r.tab='works' AND NOT EXISTS(SELECT 1 FROM volumes v WHERE v.volume_id=r.volume_id)
  UNION ALL SELECT 'work_payload_owner_conflict',r.id,r.volume_id,v.owner,p.owner,NULL
    FROM volume_refs r JOIN volume_owners v ON v.volume_id=r.volume_id
    JOIN source_owners p ON p.tab=r.tab AND p.id=r.id WHERE r.tab='works' AND v.owner<>p.owner
  UNION ALL SELECT 'work_missing_source',p.id,NULL,p.owner,NULL,NULL FROM source_owners p
    WHERE p.tab='works' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=p.owner)
  UNION ALL SELECT 'work_missing_parent',p.work_id,p.parent_id,w.owner,NULL,NULL
    FROM work_parents p LEFT JOIN work_owners w ON w.work_id=p.work_id
    WHERE NOT EXISTS(SELECT 1 FROM works parent WHERE parent.work_id=p.parent_id)
  UNION ALL SELECT 'work_foreign_parent',p.work_id,p.parent_id,c.owner,w.owner,NULL
    FROM work_parents p JOIN work_direct c ON c.work_id=p.work_id
    JOIN work_owners w ON w.work_id=p.parent_id WHERE c.owner<>w.owner

  UNION ALL SELECT 'toc_missing_volume',r.id,r.volume_id,NULL,p.owner,NULL
    FROM volume_refs r LEFT JOIN source_owners p ON p.tab=r.tab AND p.id=r.id
    WHERE r.tab='toc_entries' AND NOT EXISTS(SELECT 1 FROM volumes v WHERE v.volume_id=r.volume_id)
  UNION ALL SELECT 'toc_missing_work',r.id,r.work_id,NULL,p.owner,NULL
    FROM work_refs r LEFT JOIN source_owners p ON p.tab=r.tab AND p.id=r.id
    WHERE r.tab='toc_entries' AND NOT EXISTS(SELECT 1 FROM works w WHERE w.work_id=r.work_id)
  UNION ALL SELECT 'toc_work_volume_conflict',v.id,w.work_id,v.volume_id,wv.volume_id,NULL
    FROM volume_refs v JOIN work_refs w ON w.tab=v.tab AND w.id=v.id
    JOIN volume_refs wv ON wv.tab='works' AND wv.id=w.work_id
    WHERE v.tab='toc_entries' AND v.volume_id<>wv.volume_id
  UNION ALL SELECT 'toc_volume_work_owner_conflict',v.id,w.work_id,vo.owner,wo.owner,NULL
    FROM volume_refs v JOIN work_refs w ON w.tab=v.tab AND w.id=v.id
    JOIN volume_owners vo ON vo.volume_id=v.volume_id JOIN work_owners wo ON wo.work_id=w.work_id
    WHERE v.tab='toc_entries' AND vo.owner<>wo.owner
  UNION ALL SELECT 'toc_payload_volume_owner_conflict',v.id,v.volume_id,vo.owner,p.owner,NULL
    FROM volume_refs v JOIN volume_owners vo ON vo.volume_id=v.volume_id
    JOIN source_owners p ON p.tab=v.tab AND p.id=v.id WHERE v.tab='toc_entries' AND vo.owner<>p.owner
  UNION ALL SELECT 'toc_payload_work_owner_conflict',w.id,w.work_id,wo.owner,p.owner,NULL
    FROM work_refs w JOIN work_owners wo ON wo.work_id=w.work_id
    JOIN source_owners p ON p.tab=w.tab AND p.id=w.id WHERE w.tab='toc_entries' AND wo.owner<>p.owner
  UNION ALL SELECT 'toc_missing_source',p.id,NULL,p.owner,NULL,NULL FROM source_owners p
    WHERE p.tab='toc_entries' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=p.owner)
  UNION ALL SELECT 'invalid_work_payload_json',id,typed_volume,NULL,NULL,NULL FROM records
    WHERE tab='works' AND raw_type<>'object'
  UNION ALL SELECT 'invalid_toc_payload_json',id,typed_volume,NULL,NULL,NULL FROM records
    WHERE tab='toc_entries' AND raw_type<>'object'

  UNION ALL SELECT 'anchor_missing_start',r.anchor_id,r.paragraph_id,s.owner,NULL,NULL
    FROM anchor_refs r LEFT JOIN source_owners s ON s.tab='page_anchors' AND s.id=r.anchor_id
    WHERE r.field<>'end_paragraph_id' AND NOT EXISTS(SELECT 1 FROM paragraphs p WHERE p.paragraph_id=r.paragraph_id)
  UNION ALL SELECT 'anchor_missing_end',r.anchor_id,r.paragraph_id,s.owner,NULL,NULL
    FROM anchor_refs r LEFT JOIN source_owners s ON s.tab='page_anchors' AND s.id=r.anchor_id
    WHERE r.field='end_paragraph_id' AND NOT EXISTS(SELECT 1 FROM paragraphs p WHERE p.paragraph_id=r.paragraph_id)
  UNION ALL SELECT 'anchor_foreign_start',e.anchor_id,e.paragraph_id,s.owner,e.owner,NULL
    FROM endpoint_owners e JOIN source_owners s ON s.tab='page_anchors' AND s.id=e.anchor_id
    WHERE e.field<>'end_paragraph_id' AND s.owner<>e.owner
  UNION ALL SELECT 'anchor_foreign_end',e.anchor_id,e.paragraph_id,s.owner,e.owner,NULL
    FROM endpoint_owners e JOIN source_owners s ON s.tab='page_anchors' AND s.id=e.anchor_id
    WHERE e.field='end_paragraph_id' AND s.owner<>e.owner
  UNION ALL SELECT 'anchor_cross_source_endpoints',e.anchor_id,e.paragraph_id,s.owner,e.owner,NULL
    FROM endpoint_owners s JOIN endpoint_owners e ON e.anchor_id=s.anchor_id
    WHERE s.field<>'end_paragraph_id' AND e.field='end_paragraph_id' AND s.owner<>e.owner
  UNION ALL SELECT 'anchor_missing_volume',r.id,r.volume_id,a.owner,NULL,NULL
    FROM volume_refs r LEFT JOIN anchor_owners a ON a.anchor_id=r.id
    WHERE r.tab='page_anchors' AND NOT EXISTS(SELECT 1 FROM volumes v WHERE v.volume_id=r.volume_id)
  UNION ALL SELECT 'anchor_foreign_volume',r.id,r.volume_id,a.owner,v.owner,NULL
    FROM volume_refs r JOIN anchor_owners a ON a.anchor_id=r.id
    JOIN volume_owners v ON v.volume_id=r.volume_id WHERE r.tab='page_anchors' AND a.owner<>v.owner
  UNION ALL SELECT 'anchor_missing_work',r.id,r.work_id,a.owner,NULL,NULL
    FROM work_refs r LEFT JOIN anchor_owners a ON a.anchor_id=r.id
    WHERE r.tab='page_anchors' AND NOT EXISTS(SELECT 1 FROM works w WHERE w.work_id=r.work_id)
  UNION ALL SELECT 'anchor_foreign_work',r.id,r.work_id,a.owner,w.owner,NULL
    FROM work_refs r JOIN anchor_owners a ON a.anchor_id=r.id
    JOIN work_owners w ON w.work_id=r.work_id WHERE r.tab='page_anchors' AND a.owner<>w.owner
  UNION ALL SELECT 'anchor_typed_start_conflict',id,typed_paragraph,typed_paragraph,effective_start,NULL
    FROM anchor_canonical WHERE typed_paragraph IS NOT NULL AND typed_paragraph<>''
      AND effective_start IS NOT NULL AND typed_paragraph<>effective_start
  UNION ALL SELECT 'anchor_json_alias_conflict',id,alias_id,start_id,alias_id,NULL
    FROM anchor_values WHERE start_id IS NOT NULL AND alias_id IS NOT NULL AND start_id<>alias_id
  UNION ALL SELECT 'anchor_missing_source',s.id,a.effective_start,s.owner,NULL,NULL
    FROM source_owners s JOIN anchor_canonical a ON a.id=s.id WHERE s.tab='page_anchors'
      AND NOT EXISTS(SELECT 1 FROM source_files f WHERE f.source_file_id=s.owner)
  UNION ALL SELECT 'invalid_anchor_payload_json',id,typed_paragraph,NULL,NULL,NULL FROM records
    WHERE tab='page_anchors' AND raw_type<>'object'
  UNION ALL SELECT 'anchor_volume_work_owner_conflict',v.id,w.work_id,vo.owner,wo.owner,NULL
    FROM volume_refs v JOIN work_refs w ON w.tab=v.tab AND w.id=v.id
    JOIN volume_owners vo ON vo.volume_id=v.volume_id JOIN work_owners wo ON wo.work_id=w.work_id
    WHERE v.tab='page_anchors' AND vo.owner<>wo.owner

  UNION ALL SELECT 'typed_payload_reference_conflict',tab,id,field,CAST(typed_value AS TEXT),payload_value
    FROM typed_payload_refs WHERE typeof(typed_value) IN ('text','integer')
      AND CAST(typed_value AS TEXT)<>'' AND CAST(typed_value AS TEXT)<>payload_value
  UNION ALL SELECT 'invalid_typed_identifier',id,'source_file_id',typeof(typed_owner),NULL,tab
    FROM records WHERE typed_owner IS NOT NULL AND typeof(typed_owner) NOT IN ('text','integer')
  UNION ALL SELECT 'invalid_typed_identifier',id,'volume_id',typeof(typed_volume),NULL,tab
    FROM records WHERE typed_volume IS NOT NULL AND typeof(typed_volume) NOT IN ('text','integer')
  UNION ALL SELECT 'invalid_typed_identifier',id,'work_id',typeof(typed_work),NULL,tab
    FROM records WHERE typed_work IS NOT NULL AND typeof(typed_work) NOT IN ('text','integer')
  UNION ALL SELECT 'invalid_typed_identifier',id,'paragraph_id',typeof(typed_paragraph),NULL,tab
    FROM records WHERE typed_paragraph IS NOT NULL AND typeof(typed_paragraph) NOT IN ('text','integer')
  UNION ALL SELECT 'invalid_json_identifier',id,field,kind,CAST(value AS TEXT),tab
    FROM unique_members WHERE kind NOT IN ('text','integer','null')
  UNION ALL SELECT 'duplicate_json_identifier',id,field,CAST(n AS TEXT),NULL,tab
    FROM json_members WHERE n>1
)
SELECT DISTINCT finding,item,ref,owner,related_owner,detail FROM findings;
ROLLBACK;
