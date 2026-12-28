// Smart TV browsers can have AbortController without these newer AbortSignal methods.
// This runs before the app starts.
if (!AbortSignal.timeout) {
  AbortSignal.timeout = ms => {
    const controller = new AbortController();
    setTimeout(() => controller.abort(new DOMException('Signal timed out', 'TimeoutError')), ms);
    return controller.signal;
  };
}

if (!AbortSignal.any) {
  AbortSignal.any = signals => {
    const controller = new AbortController();
    const sources = [...signals];
    function abort(this: AbortSignal) {
      for (const source of sources) source.removeEventListener('abort', abort);
      controller.abort(this.reason);
    }
    const aborted = sources.find(source => source.aborted);
    if (aborted) controller.abort(aborted.reason);
    else for (const source of sources) source.addEventListener('abort', abort);
    return controller.signal;
  };
}

if (!AbortSignal.prototype.throwIfAborted) {
  AbortSignal.prototype.throwIfAborted = function () {
    if (this.aborted) throw this.reason ?? new DOMException('Aborted', 'AbortError');
  };
}
