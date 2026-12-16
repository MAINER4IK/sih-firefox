"""Shared constants of the SIH-Firefox build.

These values are contract points between the Python build and the JavaScript
shims in ``firefox-assets/``.  They live in one place so that a Chrome id or a
shim filename never has to be repeated in a patch, a manifest builder and a
test.
"""

from __future__ import annotations

CHROME_EXTENSION_ID = 'cmeakgjggjdlcpncigglobpjbkabhmjl'
GECKO_ADDON_ID = 'sih@steaminventoryhelper.firefox'
GECKO_MIN_VERSION = '140.0'

# Directory inside the generated package that holds the Firefox shims.
FIREFOX_DIR = 'firefox'

# Files at the Chrome package root that must not be copied into the port.
SKIP_ROOT = frozenset({'_metadata', 'manifest.json', 'service-worker.js', 'rules.json'})

# Shims copied into ``<output>/firefox/``.  Order is the background script order:
# the marker must come first because compat.js only installs the DNR polyfill
# when it sees ``__SIH_FX_BACKGROUND__``.
SHIM_FILES = (
    'background-marker.js',
    'compat.js',
    'dnr-client.js',
    'bridge-isolated.js',
    'bridge-page.js',
)
BACKGROUND_SHIMS = ('background-marker.js', 'compat.js', 'dnr-client.js')

# Chrome background bundles (they run in the event page and need the external
# messaging hooks rewritten).
BACKGROUND_BUNDLES = ('bundle/js/background.js', 'bundleAngular/backgroundAngular.js')

# Files where ``chrome-extension://`` is expected to remain after the build.
ALLOWED_CHROME_URL_LEFTOVERS = frozenset({
    'firefox/compat.js',   # the Chrome origin constant is intentional
    'js/ytEmbedFrame.js',  # upstream comment explaining why it is not used
})

# Third-party extension URLs SIH talks to.  They are not package URLs: rewriting
# them to the moz-extension base would break the integration, and Firefox cannot
# reach the Chrome id anyway, so they stay as upstream wrote them.
THIRD_PARTY_EXTENSION_URLS = (
    'chrome-extension://kdbmhfkmnlmbkgbabkdealhhbfhlmmon',  # SteamDB helper
)

# Chrome APIs that have no direct Firefox equivalent and are handled by shims.
CHROME_ONLY_API_MARKERS = (
    'chrome.runtime.onMessageExternal',
    'chrome.runtime.onConnectExternal',
    'chrome.declarativeNetRequest',
    'chrome.windows.onBoundsChanged',
    'chrome.notifications.create',
    'extraHeaders',
)
