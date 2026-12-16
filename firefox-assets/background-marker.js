/* Steam Inventory Helper - Firefox port
 * Loaded by port.py as the first background script. The DNR polyfill in
 * compat.js is installed only when this marker is present, so extension pages
 * and content scripts fall through to dnr-client.js and forward their calls to
 * the single implementation that owns the blocking webRequest listeners. */
self.__SIH_FX_BACKGROUND__ = true;
