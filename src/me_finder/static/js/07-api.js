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

  function retryableTransportFailure(error, options) {
    // AbortError 是 DOMException 而非 TypeError；取消绝不重试。
    if (!(error instanceof TypeError)) return false;
    var method = ((options && options.method) || 'GET').toUpperCase();
    if (method !== 'GET' && method !== 'HEAD') return false;
    if (options && options.signal && options.signal.aborted) return false;
    return true;
  }

  function createClient(resolveFetch) {
    function request(url, options) {
      var retries = 0;
      function attempt() {
        var promise = resolveFetch ? resolveFetch()(url, options) : fetch(url, options);
        return promise.catch(function (error) {
          if (!retryableTransportFailure(error, options)
              || retries >= TRANSPORT_RETRY_DELAYS_MS.length) throw error;
          var delay = TRANSPORT_RETRY_DELAYS_MS[retries++];
          return new Promise(function (resolve) { setTimeout(resolve, delay); }).then(attempt);
        });
      }
      return attempt();
    }

    async function requestJSON(url, options) {
      var response = await request(url, options);
      var data = {};
      try { data = await response.json(); } catch (_) { data = {}; }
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
