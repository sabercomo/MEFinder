-- MEFinder ownership diagnostics for a consistent COPY of a schema with the
-- core index tables. Open with sqlite3 -readonly. Findings are candidates,
-- not repair instructions. NULL and empty legacy owners are separate.
PRAGMA query_only=ON;
BEGIN;

-- Direct owners: missing source, unknown owner, invalid JSON, or payload conflict.
WITH direct(tab, id, owner, raw) AS (
  SELECT 'source_files', source_file_id, source_file_id, payload_json FROM source_files
  UNION ALL SELECT 'volumes', volume_id, source_file_id, payload_json FROM volumes
  UNION ALL SELECT 'paragraphs', paragraph_id, source_file_id, payload_json FROM paragraphs
  UNION ALL SELECT 'pdf_pages', CAST(row_id AS TEXT), source_file_id, payload_json FROM pdf_pages
  UNION ALL SELECT 'pdf_page_mappings', CAST(row_id AS TEXT), source_file_id, payload_json FROM pdf_page_mappings
  UNION ALL SELECT 'pdf_import_runs', CAST(row_id AS TEXT), source_file_id, payload_json FROM pdf_import_runs
  UNION ALL SELECT 'audit_issues', CAST(row_id AS TEXT), source_file_id, payload_json FROM audit_issues
), checked AS (
  SELECT *,
    CASE WHEN raw IS NOT NULL AND json_valid(raw) THEN json_type(raw) ELSE '' END AS raw_type,
    CAST(json_extract(
      CASE WHEN raw IS NOT NULL AND json_valid(raw)
        THEN CASE WHEN json_type(raw)='object' THEN raw ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner
  FROM direct
)
SELECT 'unknown_direct_owner' AS finding, tab, id, owner, payload_owner FROM checked WHERE owner IS NULL OR owner=''
UNION ALL SELECT 'missing_source', tab, id, owner, payload_owner FROM checked c
  WHERE owner IS NOT NULL AND owner<>'' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=c.owner)
UNION ALL SELECT 'payload_missing_source', tab, id, owner, payload_owner FROM checked c
  WHERE payload_owner IS NOT NULL AND payload_owner<>''
    AND (owner IS NULL OR owner='' OR owner<>payload_owner)
    AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=c.payload_owner)
UNION ALL SELECT 'typed_payload_owner_conflict', tab, id, owner, payload_owner FROM checked
  WHERE owner IS NOT NULL AND owner<>'' AND payload_owner IS NOT NULL AND payload_owner<>'' AND owner<>payload_owner
UNION ALL SELECT 'invalid_payload_json', tab, id, owner, NULL FROM checked WHERE raw_type<>'object';

-- Paragraph references: resolve legacy payload volume/work/owner and ancestor work owners.
WITH RECURSIVE vol_owners AS (
  SELECT v.volume_id,
    v.source_file_id AS typed_owner,
    CAST(json_extract(
      CASE WHEN v.payload_json IS NOT NULL AND json_valid(v.payload_json)
        THEN CASE WHEN json_type(v.payload_json)='object' THEN v.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner,
    COALESCE(
      NULLIF(v.source_file_id,''),
      CAST(json_extract(
        CASE WHEN v.payload_json IS NOT NULL AND json_valid(v.payload_json)
          THEN CASE WHEN json_type(v.payload_json)='object' THEN v.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.source_file_id'
      ) AS TEXT)
    ) AS owner
  FROM volumes v
), work_base AS (
  SELECT w.work_id,
    COALESCE(
      NULLIF(w.volume_id,''),
      CAST(json_extract(
        CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
          THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.volume_id'
      ) AS TEXT)
    ) AS effective_volume_id,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.parent_work_id'
    ) AS TEXT) AS parent_id
  FROM works w
), work_direct AS (
  SELECT wb.*, COALESCE(NULLIF(vo.owner,''), wb.payload_owner) AS direct_owner
  FROM work_base wb LEFT JOIN vol_owners vo ON vo.volume_id=wb.effective_volume_id
), work_chain(root_id, owner, parent_id, visited, depth) AS (
  SELECT work_id, NULLIF(direct_owner,''), NULLIF(parent_id,''), char(31)||work_id||char(31), 0
  FROM work_direct
  UNION ALL
  SELECT wc.root_id, NULLIF(wd.direct_owner,''), NULLIF(wd.parent_id,''),
    wc.visited||wd.work_id||char(31), wc.depth+1
  FROM work_chain wc JOIN work_direct wd ON wd.work_id=wc.parent_id
  WHERE wc.owner IS NULL AND wc.depth<256
    AND instr(wc.visited, char(31)||wd.work_id||char(31))=0
), work_owners AS (
  SELECT wd.work_id, wd.effective_volume_id AS volume_id, wd.payload_owner,
    MAX(wc.owner) AS owner
  FROM work_direct wd JOIN work_chain wc ON wc.root_id=wd.work_id
  GROUP BY wd.work_id, wd.effective_volume_id, wd.payload_owner
), para_rows AS (
  SELECT p.paragraph_id,
    COALESCE(
      NULLIF(p.source_file_id,''),
      CAST(json_extract(
        CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
          THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.source_file_id'
      ) AS TEXT)
    ) AS owner,
    COALESCE(
      NULLIF(p.volume_id,''),
      CAST(json_extract(
        CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
          THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.volume_id'
      ) AS TEXT)
    ) AS volume_id,
    COALESCE(
      NULLIF(p.work_id,''),
      CAST(json_extract(
        CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
          THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.work_id'
      ) AS TEXT)
    ) AS work_id
  FROM paragraphs p
)
SELECT 'paragraph_missing_volume' AS finding, p.paragraph_id, p.owner AS source_file_id, p.volume_id, NULL AS related_owner
FROM para_rows p LEFT JOIN vol_owners v ON v.volume_id=p.volume_id
WHERE p.volume_id IS NOT NULL AND p.volume_id<>'' AND v.volume_id IS NULL
UNION ALL SELECT 'paragraph_foreign_volume', p.paragraph_id, p.owner, p.volume_id,
  CASE WHEN v.owner IS NOT NULL AND v.owner<>'' AND p.owner<>v.owner THEN v.owner ELSE v.payload_owner END
FROM para_rows p JOIN vol_owners v ON v.volume_id=p.volume_id
WHERE p.owner IS NOT NULL AND p.owner<>''
  AND (
    (v.owner IS NOT NULL AND v.owner<>'' AND p.owner<>v.owner)
    OR (v.payload_owner IS NOT NULL AND v.payload_owner<>'' AND p.owner<>v.payload_owner)
  )
UNION ALL SELECT 'paragraph_missing_work', p.paragraph_id, p.owner, p.work_id, NULL
FROM para_rows p LEFT JOIN work_owners w ON w.work_id=p.work_id
WHERE p.work_id IS NOT NULL AND p.work_id<>'' AND w.work_id IS NULL
UNION ALL SELECT 'paragraph_foreign_work', p.paragraph_id, p.owner, p.work_id,
  CASE WHEN w.owner IS NOT NULL AND w.owner<>'' AND p.owner<>w.owner THEN w.owner ELSE w.payload_owner END
FROM para_rows p JOIN work_owners w ON w.work_id=p.work_id
WHERE p.owner IS NOT NULL AND p.owner<>''
  AND (
    (w.owner IS NOT NULL AND w.owner<>'' AND p.owner<>w.owner)
    OR (w.payload_owner IS NOT NULL AND w.payload_owner<>'' AND p.owner<>w.payload_owner)
  )
UNION ALL SELECT 'paragraph_work_volume_conflict', p.paragraph_id, p.owner, p.work_id, w.volume_id
FROM para_rows p JOIN work_owners w ON w.work_id=p.work_id
WHERE p.volume_id IS NOT NULL AND p.volume_id<>'' AND w.volume_id IS NOT NULL AND w.volume_id<>'' AND p.volume_id<>w.volume_id;

-- Catalog rows and TOC references, including owners held only in JSON or parent works.
WITH RECURSIVE vol_owners AS (
  SELECT v.volume_id,
    COALESCE(
      NULLIF(v.source_file_id,''),
      CAST(json_extract(
        CASE WHEN v.payload_json IS NOT NULL AND json_valid(v.payload_json)
          THEN CASE WHEN json_type(v.payload_json)='object' THEN v.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.source_file_id'
      ) AS TEXT)
    ) AS owner
  FROM volumes v
), work_base AS (
  SELECT w.work_id, w.payload_json,
    CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json) THEN json_type(w.payload_json) ELSE '' END AS raw_type,
    COALESCE(
      NULLIF(w.volume_id,''),
      CAST(json_extract(
        CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
          THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.volume_id'
      ) AS TEXT)
    ) AS volume_id,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.parent_work_id'
    ) AS TEXT) AS parent_id
  FROM works w
), work_rows AS (
  SELECT wb.*, v.owner AS volume_owner, v.volume_id AS found_volume,
    COALESCE(NULLIF(v.owner,''), wb.payload_owner) AS direct_owner
  FROM work_base wb LEFT JOIN vol_owners v ON v.volume_id=wb.volume_id
), work_chain(root_id, owner, parent_id, visited, depth) AS (
  SELECT work_id, NULLIF(direct_owner,''), NULLIF(parent_id,''), char(31)||work_id||char(31), 0
  FROM work_rows
  UNION ALL
  SELECT wc.root_id, NULLIF(wr.direct_owner,''), NULLIF(wr.parent_id,''),
    wc.visited||wr.work_id||char(31), wc.depth+1
  FROM work_chain wc JOIN work_rows wr ON wr.work_id=wc.parent_id
  WHERE wc.owner IS NULL AND wc.depth<256
    AND instr(wc.visited, char(31)||wr.work_id||char(31))=0
), work_resolved AS (
  SELECT root_id AS work_id, MAX(owner) AS owner FROM work_chain GROUP BY root_id
), wr AS (
  SELECT r.*, res.owner FROM work_rows r JOIN work_resolved res ON res.work_id=r.work_id
), toc_base AS (
  SELECT t.row_id, t.payload_json,
    CASE WHEN t.payload_json IS NOT NULL AND json_valid(t.payload_json) THEN json_type(t.payload_json) ELSE '' END AS raw_type,
    COALESCE(
      NULLIF(t.volume_id,''),
      CAST(json_extract(
        CASE WHEN t.payload_json IS NOT NULL AND json_valid(t.payload_json)
          THEN CASE WHEN json_type(t.payload_json)='object' THEN t.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.volume_id'
      ) AS TEXT)
    ) AS volume_id,
    COALESCE(
      NULLIF(t.work_id,''),
      CAST(json_extract(
        CASE WHEN t.payload_json IS NOT NULL AND json_valid(t.payload_json)
          THEN CASE WHEN json_type(t.payload_json)='object' THEN t.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.work_id'
      ) AS TEXT)
    ) AS work_id,
    CAST(json_extract(
      CASE WHEN t.payload_json IS NOT NULL AND json_valid(t.payload_json)
        THEN CASE WHEN json_type(t.payload_json)='object' THEN t.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner
  FROM toc_entries t
), tr AS (
  SELECT t.*, v.owner AS volume_owner, w.owner AS work_owner,
    v.volume_id AS found_volume, w.work_id AS found_work, w.volume_id AS work_volume
  FROM toc_base t LEFT JOIN vol_owners v ON v.volume_id=t.volume_id
  LEFT JOIN wr w ON w.work_id=t.work_id
)
SELECT 'work_missing_volume' AS finding, work_id AS record_id, volume_id AS ref, owner, payload_owner FROM wr
WHERE volume_id IS NOT NULL AND volume_id<>'' AND found_volume IS NULL
UNION ALL SELECT 'work_payload_owner_conflict', work_id, volume_id, volume_owner, payload_owner FROM wr
WHERE volume_owner IS NOT NULL AND volume_owner<>'' AND payload_owner IS NOT NULL AND payload_owner<>'' AND volume_owner<>payload_owner
UNION ALL SELECT 'work_missing_source', work_id, volume_id, payload_owner, NULL FROM wr
WHERE payload_owner IS NOT NULL AND payload_owner<>'' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=wr.payload_owner)
UNION ALL SELECT 'work_missing_parent', c.work_id, c.parent_id, c.owner, NULL FROM wr c LEFT JOIN wr p ON p.work_id=c.parent_id
WHERE c.parent_id IS NOT NULL AND c.parent_id<>'' AND p.work_id IS NULL
UNION ALL SELECT 'work_foreign_parent', c.work_id, c.parent_id, c.owner, p.owner FROM wr c JOIN wr p ON p.work_id=c.parent_id
WHERE c.owner IS NOT NULL AND c.owner<>'' AND p.owner IS NOT NULL AND p.owner<>'' AND c.owner<>p.owner
UNION ALL SELECT 'toc_missing_volume', CAST(row_id AS TEXT), volume_id, volume_owner, payload_owner FROM tr
WHERE volume_id IS NOT NULL AND volume_id<>'' AND found_volume IS NULL
UNION ALL SELECT 'toc_missing_work', CAST(row_id AS TEXT), work_id, work_owner, payload_owner FROM tr
WHERE work_id IS NOT NULL AND work_id<>'' AND found_work IS NULL
UNION ALL SELECT 'toc_work_volume_conflict', CAST(row_id AS TEXT), work_id, volume_id, work_volume FROM tr
WHERE volume_id IS NOT NULL AND volume_id<>'' AND work_volume IS NOT NULL AND work_volume<>'' AND volume_id<>work_volume
UNION ALL SELECT 'toc_volume_work_owner_conflict', CAST(row_id AS TEXT), work_id, volume_owner, work_owner FROM tr
WHERE volume_owner IS NOT NULL AND volume_owner<>'' AND work_owner IS NOT NULL AND work_owner<>'' AND volume_owner<>work_owner
UNION ALL SELECT 'toc_payload_volume_owner_conflict', CAST(row_id AS TEXT), volume_id, volume_owner, payload_owner FROM tr
WHERE volume_owner IS NOT NULL AND volume_owner<>'' AND payload_owner IS NOT NULL AND payload_owner<>'' AND volume_owner<>payload_owner
UNION ALL SELECT 'toc_payload_work_owner_conflict', CAST(row_id AS TEXT), work_id, work_owner, payload_owner FROM tr
WHERE work_owner IS NOT NULL AND work_owner<>'' AND payload_owner IS NOT NULL AND payload_owner<>'' AND work_owner<>payload_owner
UNION ALL SELECT 'toc_missing_source', CAST(row_id AS TEXT), volume_id, payload_owner, NULL FROM tr
WHERE payload_owner IS NOT NULL AND payload_owner<>'' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=tr.payload_owner)
UNION ALL SELECT 'invalid_work_payload_json', work_id, volume_id, owner, NULL FROM wr WHERE raw_type<>'object'
UNION ALL SELECT 'invalid_toc_payload_json', CAST(row_id AS TEXT), volume_id, volume_owner, NULL FROM tr WHERE raw_type<>'object';

-- Anchor typed paragraph_id is an alias for canonical start_paragraph_id.
-- Older v2 rows may have a NULL typed column. Resolve their JSON instead.
WITH RECURSIVE vol_owners AS (
  SELECT v.volume_id,
    COALESCE(
      NULLIF(v.source_file_id,''),
      CAST(json_extract(
        CASE WHEN v.payload_json IS NOT NULL AND json_valid(v.payload_json)
          THEN CASE WHEN json_type(v.payload_json)='object' THEN v.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.source_file_id'
      ) AS TEXT)
    ) AS owner
  FROM volumes v
), work_base AS (
  SELECT w.work_id,
    COALESCE(
      NULLIF(w.volume_id,''),
      CAST(json_extract(
        CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
          THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.volume_id'
      ) AS TEXT)
    ) AS volume_id,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.source_file_id'
    ) AS TEXT) AS payload_owner,
    CAST(json_extract(
      CASE WHEN w.payload_json IS NOT NULL AND json_valid(w.payload_json)
        THEN CASE WHEN json_type(w.payload_json)='object' THEN w.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.parent_work_id'
    ) AS TEXT) AS parent_id
  FROM works w
), work_direct AS (
  SELECT wb.*, COALESCE(NULLIF(v.owner,''), wb.payload_owner) AS direct_owner
  FROM work_base wb LEFT JOIN vol_owners v ON v.volume_id=wb.volume_id
), work_chain(root_id, owner, parent_id, visited, depth) AS (
  SELECT work_id, NULLIF(direct_owner,''), NULLIF(parent_id,''), char(31)||work_id||char(31), 0
  FROM work_direct
  UNION ALL
  SELECT wc.root_id, NULLIF(wd.direct_owner,''), NULLIF(wd.parent_id,''),
    wc.visited||wd.work_id||char(31), wc.depth+1
  FROM work_chain wc JOIN work_direct wd ON wd.work_id=wc.parent_id
  WHERE wc.owner IS NULL AND wc.depth<256
    AND instr(wc.visited, char(31)||wd.work_id||char(31))=0
), work_owners AS (
  SELECT root_id AS work_id, MAX(owner) AS owner FROM work_chain GROUP BY root_id
), para_owners AS (
  SELECT p.paragraph_id,
    COALESCE(
      NULLIF(p.source_file_id,''),
      CAST(json_extract(
        CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
          THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
          ELSE '{}' END,
        '$.source_file_id'
      ) AS TEXT),
      NULLIF(v.owner,''),
      NULLIF(w.owner,'')
    ) AS owner
  FROM paragraphs p
  LEFT JOIN vol_owners v ON v.volume_id=COALESCE(
    NULLIF(p.volume_id,''),
    CAST(json_extract(
      CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
        THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.volume_id'
    ) AS TEXT)
  )
  LEFT JOIN work_owners w ON w.work_id=COALESCE(
    NULLIF(p.work_id,''),
    CAST(json_extract(
      CASE WHEN p.payload_json IS NOT NULL AND json_valid(p.payload_json)
        THEN CASE WHEN json_type(p.payload_json)='object' THEN p.payload_json ELSE '{}' END
        ELSE '{}' END,
      '$.work_id'
    ) AS TEXT)
  )
), raw AS (
  SELECT *,
    CASE WHEN payload_json IS NOT NULL AND json_valid(payload_json) THEN json_type(payload_json) ELSE '' END AS raw_type,
    CASE WHEN payload_json IS NOT NULL AND json_valid(payload_json)
      THEN CASE WHEN json_type(payload_json)='object' THEN payload_json ELSE '{}' END
      ELSE '{}' END AS j
  FROM page_anchors
), a AS (
  SELECT row_id, paragraph_id, raw_type,
    CAST(json_extract(j,'$.source_file_id') AS TEXT) AS owner,
    CAST(json_extract(j,'$.start_paragraph_id') AS TEXT) AS start_id,
    CAST(json_extract(j,'$.end_paragraph_id') AS TEXT) AS end_id,
    CAST(json_extract(j,'$.paragraph_id') AS TEXT) AS alias_id,
    CAST(json_extract(j,'$.volume_id') AS TEXT) AS volume_id,
    CAST(json_extract(j,'$.work_id') AS TEXT) AS work_id
  FROM raw
), resolved AS (
  SELECT a.*, COALESCE(NULLIF(start_id,''),NULLIF(alias_id,''),NULLIF(paragraph_id,'')) AS effective_start FROM a
), links AS (
  SELECT r.*,
    sp.paragraph_id AS found_start, sp.owner AS start_owner,
    ep.paragraph_id AS found_end, ep.owner AS end_owner,
    v.volume_id AS found_volume, v.owner AS volume_owner,
    w.work_id AS found_work, w.owner AS work_owner,
    COALESCE(NULLIF(r.owner,''), NULLIF(sp.owner,''), NULLIF(ep.owner,'')) AS effective_owner
  FROM resolved r
  LEFT JOIN para_owners sp ON sp.paragraph_id=r.effective_start
  LEFT JOIN para_owners ep ON ep.paragraph_id=r.end_id
  LEFT JOIN vol_owners v ON v.volume_id=r.volume_id
  LEFT JOIN work_owners w ON w.work_id=r.work_id
)
SELECT 'anchor_missing_start' AS finding, row_id, effective_start AS ref, owner, start_owner AS related_owner FROM links
WHERE effective_start IS NOT NULL AND found_start IS NULL
UNION ALL SELECT 'anchor_missing_end', row_id, end_id, owner, end_owner FROM links
WHERE end_id IS NOT NULL AND end_id<>'' AND found_end IS NULL
UNION ALL SELECT 'anchor_foreign_start', row_id, effective_start, owner, start_owner FROM links
WHERE owner IS NOT NULL AND owner<>'' AND start_owner IS NOT NULL AND start_owner<>'' AND owner<>start_owner
UNION ALL SELECT 'anchor_foreign_end', row_id, end_id, owner, end_owner FROM links
WHERE owner IS NOT NULL AND owner<>'' AND end_owner IS NOT NULL AND end_owner<>'' AND owner<>end_owner
UNION ALL SELECT 'anchor_cross_source_endpoints', row_id, end_id, start_owner, end_owner FROM links
WHERE start_owner IS NOT NULL AND start_owner<>'' AND end_owner IS NOT NULL AND end_owner<>'' AND start_owner<>end_owner
UNION ALL SELECT 'anchor_missing_volume', row_id, volume_id, effective_owner, NULL FROM links
WHERE volume_id IS NOT NULL AND volume_id<>'' AND found_volume IS NULL
UNION ALL SELECT 'anchor_foreign_volume', row_id, volume_id, effective_owner, volume_owner FROM links
WHERE effective_owner IS NOT NULL AND effective_owner<>'' AND volume_owner IS NOT NULL AND volume_owner<>'' AND effective_owner<>volume_owner
UNION ALL SELECT 'anchor_missing_work', row_id, work_id, effective_owner, NULL FROM links
WHERE work_id IS NOT NULL AND work_id<>'' AND found_work IS NULL
UNION ALL SELECT 'anchor_foreign_work', row_id, work_id, effective_owner, work_owner FROM links
WHERE effective_owner IS NOT NULL AND effective_owner<>'' AND work_owner IS NOT NULL AND work_owner<>'' AND effective_owner<>work_owner
UNION ALL SELECT 'anchor_typed_start_conflict', row_id, paragraph_id, paragraph_id, effective_start FROM links
WHERE paragraph_id IS NOT NULL AND paragraph_id<>'' AND effective_start IS NOT NULL AND paragraph_id<>effective_start
UNION ALL SELECT 'anchor_json_alias_conflict', row_id, alias_id, start_id, alias_id FROM links
WHERE start_id IS NOT NULL AND start_id<>'' AND alias_id IS NOT NULL AND alias_id<>'' AND start_id<>alias_id
UNION ALL SELECT 'anchor_missing_source', row_id, effective_start, owner, NULL FROM links l
WHERE owner IS NOT NULL AND owner<>'' AND NOT EXISTS(SELECT 1 FROM source_files s WHERE s.source_file_id=l.owner)
UNION ALL SELECT 'invalid_anchor_payload_json', row_id, effective_start, owner, NULL FROM links WHERE raw_type<>'object';

-- Existing nonempty typed/payload IDs must agree. Missing/NULL JSON fields
-- are not corruption by themselves (sparse and historic payloads exist).
WITH refs(tab,id,field,typed,raw) AS (
  SELECT 'volumes',volume_id,'volume_id',volume_id,payload_json FROM volumes
  UNION ALL SELECT 'works',work_id,'work_id',work_id,payload_json FROM works
  UNION ALL SELECT 'works',work_id,'volume_id',volume_id,payload_json FROM works
  UNION ALL SELECT 'paragraphs',paragraph_id,'paragraph_id',paragraph_id,payload_json FROM paragraphs
  UNION ALL SELECT 'paragraphs',paragraph_id,'volume_id',volume_id,payload_json FROM paragraphs
  UNION ALL SELECT 'paragraphs',paragraph_id,'work_id',work_id,payload_json FROM paragraphs
  UNION ALL SELECT 'toc_entries',CAST(row_id AS TEXT),'volume_id',volume_id,payload_json FROM toc_entries
  UNION ALL SELECT 'toc_entries',CAST(row_id AS TEXT),'work_id',work_id,payload_json FROM toc_entries
), parsed AS (
  SELECT *,
    CAST(json_extract(
      CASE WHEN raw IS NOT NULL AND json_valid(raw)
        THEN CASE WHEN json_type(raw)='object' THEN raw ELSE '{}' END
        ELSE '{}' END,
      '$.'||field
    ) AS TEXT) AS stored
  FROM refs
)
SELECT 'typed_payload_reference_conflict' AS finding,tab,id,field,typed,stored FROM parsed
WHERE typed IS NOT NULL AND typed<>'' AND stored IS NOT NULL AND stored<>'' AND typed<>stored;
ROLLBACK;
