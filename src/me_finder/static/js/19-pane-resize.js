(function () {  // module: 19-pane-resize.js
  'use strict';

  for (const handle of document.querySelectorAll('[data-pane-width]')) {
    const layout = handle.parentElement;
    const pane = document.getElementById(handle.getAttribute('aria-controls'));
    const peer = document.getElementById(handle.dataset.peer);
    const {paneWidth, min, reserve} = handle.dataset;
    const sign = handle.hasAttribute('data-right') ? -1 : 1;
    let drag;
    const bounds = () => [Number(min), Math.max(Number(min),
      Math.floor(layout.clientWidth - Number(reserve) - (peer?.offsetWidth || 0) - 12))];
    const syncAria = () => {
      if (!handle.offsetWidth) return;
      const [low, high] = bounds();
      handle.setAttribute('aria-valuemin', low);
      handle.setAttribute('aria-valuemax', high);
      handle.setAttribute('aria-valuenow', Math.max(low, Math.min(high, pane.offsetWidth)));
    };
    const setWidth = width => {
      const [low, high] = bounds();
      layout.style.setProperty(paneWidth, Math.round(Math.max(low, Math.min(high, width))) + 'px');
      syncAria();
    };
    const reset = () => {
      layout.style.removeProperty(paneWidth);
      syncAria();
    };
    handle.addEventListener('pointerdown', event => {
      if (event.button !== 0 || drag) return;
      event.preventDefault();
      handle.focus({preventScroll: true});
      handle.setPointerCapture(event.pointerId);
      handle.classList.add('is-dragging');
      drag = {id: event.pointerId, x: event.clientX, width: pane.offsetWidth};
    });
    handle.addEventListener('pointermove', event => {
      if (drag?.id === event.pointerId) setWidth(drag.width + sign * (event.clientX - drag.x));
    });
    handle.addEventListener('lostpointercapture', () => {
      drag = null;
      handle.classList.remove('is-dragging');
    });
    handle.addEventListener('dblclick', reset);
    handle.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home'].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Home') reset();
      else setWidth(pane.offsetWidth + sign * (event.key === 'ArrowRight' ? 1 : -1) * (event.shiftKey ? 40 : 16));
    });
    const observer = new ResizeObserver(syncAria);
    observer.observe(pane);
    observer.observe(layout);
  }
}());
