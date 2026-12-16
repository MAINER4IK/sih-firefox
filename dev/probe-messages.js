(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const send = (msg) =>
    new Promise((res) => {
      const t0 = Date.now();
      try {
        chrome.runtime.sendMessage(chrome.runtime.id, msg, (r) => {
          res({ msg: msg.type, ms: Date.now() - t0, reply: r === undefined ? 'undefined' : JSON.stringify(r).slice(0, 200), err: (chrome.runtime.lastError && chrome.runtime.lastError.message) || null });
        });
      } catch (e) {
        res({ msg: msg.type, throw: String(e) });
      }
    });

  const out = [];
  out.push(await send({ type: 'BACKGROUND_GET_STEAM_TIME_OFFSET' }));
  out.push(await send({ type: 'BACKGROUND_GET_SDA_SETTINGS' }));
  out.push(await send({ type: 'BACKGROUND_GET_SDA_ACCOUNTS' }));
  out.push(await send({ type: 'BACKGROUND_SDA_GET_HISTORY' }));
  out.push(await send({ type: 'BACKGROUND_GET_AVAILABLE_SDA_BY_STEAM_ID', data: { steamId: '76561190000000000' } }));
  out.push(
    await send({
      type: 'BACKGROUND_SDA_MULTI_IMPORT_ACCOUNTS',
      data: {
        accounts: [
          {
            steamId: '76561190000000004',
            fileName: '76561190000000004.maFile',
            mafile: {
              shared_secret: 'MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMg==',
              serial_number: 4242,
              revocations: {},
              uri: 'https://steamcommunity.com/login/home',
              server_time: Math.floor(Date.now() / 1000),
              account_name: 'fxtest2',
              token_gid: 'MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMg==',
              identity_secret: 'MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMg==',
              secret_1: 'MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMg==',
              status: 1,
              device_id: 'android:0011223344556677',
              phone_number_hint: ''
            }
          }
        ],
        manifest: null,
        passkey: null,
        accountSettings: { enable_notification: false, wait_delay_sec: 60, wait_all_accounts: false, market_autoconfirm: false, trades_autoconfirm: false, market_purchase_autoconfirm: false }
      }
    })
  );
  return JSON.stringify(out, null, 1);
})()
