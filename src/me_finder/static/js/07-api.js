/* 统一请求出口：前端所有到本机后端的 HTTP 请求都经这里发出。
   - MEFinderApi.fetch：与原生 fetch 签名、返回值一致，只做收口；
     需要自己看 status / 读文本 / 传二进制（分片上传）的调用点用它。
   - MEFinderApi.requestJSON / getJSON / postJSON：解析 JSON，
     !resp.ok 或 data.error 时抛出带 status / code / payload 的 Error，
     message 取后端的中文 error。
   - MEFinderApi.withFetch(resolveFetch)：同一套封装，但每次请求时调用
     resolveFetch() 取实际的 fetch（阅读器 configure({fetch}) 注入用）。
   - 传输层失败（WKWebView「Load failed」/ Chromium「Failed to fetch」这类
     TypeError）只对幂等的 GET/HEAD 有界重试（500ms、2s 各一次）；
     POST 等写请求、AbortError 取消、已 abort 的 signal 与 HTTP 错误响应
     一律不重试。见 docs/issues/wkwebview-load-failed-lock-convoy.md。
   其他文件禁止直接调用原生 fetch（test_frontend_assets 棘轮守卫）。 */
(function (global) {  // module: 07-api.js
  var TRANSPORT_RETRY_DELAYS_MS = [500, 2000];

  // Keep one retry budget even when a client delegates to another API client.
  var managedFetches = new WeakSet();

  function isRequest(input) {
    return typeof Request !== 'undefined' && input instanceof Request;
  }

  function requestMethod(input, options) {
    var nativeRequest = isRequest(input);
    // Unknown inputs (including cross-realm objects) are not safe to replay.
    if (!nativeRequest && typeof input !== 'string'
        && !(typeof URL !== 'undefined' && input instanceof URL)) return '';
    var method = options && options.method !== undefined
      ? options.method : (nativeRequest ? input.method : 'GET');
    return typeof method === 'string' ? method.toUpperCase() : '';
  }

  function requestSignal(input, options) {
    // An explicit null signal overrides Request.signal; undefined inherits it.
    if (options && options.signal !== undefined) return options.signal;
    return isRequest(input) ? input.signal : null;
  }

  function abortReason(signal) {
    return signal.reason !== undefined ? signal.reason
      : new DOMException('The operation was aborted.', 'AbortError');
  }

  function retryableTransportFailure(error, method, signal) {
    if (!(error instanceof TypeError) || error.name === 'AbortError') return false;
    if (method !== 'GET' && method !== 'HEAD') return false;
    return !(signal && signal.aborted);
  }

  function waitForRetry(delay, signal) {
    return new Promise(function (resolve, reject) {
      var timer;
      function cleanup() {
        clearTimeout(timer);
        if (signal && typeof signal.removeEventListener === 'function') {
          signal.removeEventListener('abort', onAbort);
        }
      }
      function onAbort() {
        cleanup();
        reject(abortReason(signal));
      }
      if (signal && signal.aborted) { onAbort(); return; }
      timer = setTimeout(function () { cleanup(); resolve(); }, delay);
      if (signal && typeof signal.addEventListener === 'function') {
        signal.addEventListener('abort', onAbort, {once: true});
      }
      if (signal && signal.aborted) onAbort();
    });
  }

  function createClient(resolveFetch) {
    function request(url, options) {
      // Resolve once per logical request, not again for every retry.
      var candidate = resolveFetch ? resolveFetch() : null;
      if (resolveFetch && managedFetches.has(candidate)) return candidate(url, options);
      var method = requestMethod(url, options);
      var signal = requestSignal(url, options);
      var retries = 0;
      function attempt() {
        var promise = resolveFetch ? candidate.call(global, url, options) : fetch(url, options);
        return promise.catch(function (error) {
          if (!retryableTransportFailure(error, method, signal)
              || retries >= TRANSPORT_RETRY_DELAYS_MS.length) throw error;
          var delay = TRANSPORT_RETRY_DELAYS_MS[retries++];
          return waitForRetry(delay, signal).then(function () {
            if (signal && signal.aborted) throw abortReason(signal);
            // Do not replay a request whose method or signal changed during backoff.
            if (requestMethod(url, options) !== method
                || requestSignal(url, options) !== signal) throw error;
            return attempt();
          });
        });
      }
      return attempt();
    }
    managedFetches.add(request);

    async function requestJSON(url, options) {
      var signal = requestSignal(url, options);
      var response = await request(url, options);
      var data = {};
      try { data = await response.json(); } catch (error) {
        // Do not report a lost or aborted body as success, or replay the HTTP request.
        // Preserve the existing empty/non-JSON fallback and HTTP error status.
        if ((signal && signal.aborted) || (error && error.name === 'AbortError')
            || (response.ok && !(error instanceof SyntaxError))) throw error;
      }
      if (!response.ok || (data && data.error)) {
        var error = new Error((data && data.error) || '请求失败');
        error.status = response.status;
        error.code = (data && data.code) || '';
        error.payload = data;
        throw error;
      }
      return data;
    }

    function getJSON(url, options) {
      return requestJSON(url, Object.assign({cache: 'no-store'}, options || {}));
    }

    function postJSON(url, payload, options) {
      return requestJSON(url, Object.assign({
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
        body: JSON.stringify(payload || {})
      }, options || {}));
    }

    return Object.freeze({
      fetch: request,
      requestJSON: requestJSON,
      getJSON: getJSON,
      postJSON: postJSON
    });
  }

  var defaultClient = createClient(null);

  global.MEFinderApi = Object.freeze({
    fetch: defaultClient.fetch,
    requestJSON: defaultClient.requestJSON,
    getJSON: defaultClient.getJSON,
    postJSON: defaultClient.postJSON,
    withFetch: createClient
  });
}(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this)));
