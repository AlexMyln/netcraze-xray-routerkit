'use strict';
const themeButton = document.getElementById('theme-toggle');
function applyTheme(theme) {
  const dark = theme === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.getElementById('theme-label').textContent = dark ? 'Светлая' : 'Тёмная';
  const action = dark ? 'Включить светлую тему' : 'Включить тёмную тему';
  themeButton.setAttribute('aria-label', action);
  themeButton.title = action;
}
let savedTheme = 'light';
try { savedTheme = localStorage.getItem('routerkit-theme') || 'light'; } catch (_) {}
applyTheme(savedTheme);
themeButton.addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  applyTheme(theme);
  try { localStorage.setItem('routerkit-theme', theme); } catch (_) {}
});
window.addEventListener('storage', event => {
  if (event.key === 'routerkit-theme' || event.key === null) applyTheme(event.newValue);
});
const $ = id => document.getElementById(id);
const state = {csrf: null, snapshot: null, busy: false, sourceKind: 'json', sourceNodes: null, update: null};
const errors = {
  REMOTE_REQUEST_CONFLICT: 'Уже сохранён другой запрос или изменилась TLS identity/версия. Отмените прежний запрос и сделайте новый явный выбор.',
  REMOTE_REQUEST_STALE: 'Запрос устарел. Отмените его и подготовьте новый для текущей панели.',
  REMOTE_ORIGIN_INVALID: 'Нужен точный HTTPS-адрес домена без пути. Допустимые внешние порты: 443, 5083, 5443, 8083, 8443, 65083.',
  REMOTE_SCOPE_REQUIRED: 'Явно выберите облако, домен и native HTTPS scope.',
  REMOTE_REQUEST_INVALID: 'Проверьте адрес и имя native учётной записи.',
  SOURCE_RECOVERY_REQUIRED: 'Импорт был прерван. Восстановите прежние профили и источник, чтобы продолжить.',
  AUTH_REQUIRED: 'Войдите в панель, чтобы продолжить.', LOGIN_FAILED: 'Пароль не подошёл. Проверьте его и попробуйте ещё раз.',
  LOGIN_RATE_LIMIT: 'Слишком много попыток входа. Подождите минуту.', BUSY: 'RouterKit выполняет другую операцию. Подождите её завершения.',
  TRUST_NOT_CONFIGURED: 'Канал обновлений не настроен.', NATIVE_TRANSPORT_REQUIRED: 'Управление устройствами недоступно: нужен локальный транспорт ndmc.',
  NATIVE_STATE_UNPROVEN: 'Состояние политик подключения не подтверждено. Изменения устройств недоступны.',
  NATIVE_RECOVERY_HANDOFF: 'Изменение устройства прервана. Нужна проверка сохранённого состояния оператором; повторное применение заблокировано.',
  STARTUP_STATE_DRIFT: 'Сохранённые и текущие политики роутера различаются. Сначала оператору нужно разрешить эти несохранённые изменения.',
  STARTUP_CHECKPOINT_REQUIRED: 'Не удалось получить сохранённую конфигурацию роутера. Устройства не изменены.',
  SAVED_ORDINARY_PATH_REQUIRED: 'Сохранённый обычный путь отсутствует. Сначала нужен явный выбор пути оператором.',
  ORDINARY_PATH_SELECTION_REQUIRED: 'Текущий путь не подтверждён как обычный. Нужен явный выбор оператором.',
  PROTECTED_SUBSCRIPTION_HANDOFF: 'Этот runtime использует подписку. Выберите HTTPS-источник, чтобы сохранить её точные привязки.',
  SELECTION_STALE: 'Конфигурация изменилась. Прочитайте источник заново и повторите явный выбор.',
  EXACT_INSTALLED_SLOTS_REQUIRED: 'Выберите отдельный узел для каждого существующего профиля.',
  OPERATION_FAILED: 'Операция не завершена. Настройки и границу восстановления нужно проверить.',
  RECOVERY_REQUIRED: 'RouterKit восстанавливает прерванное обновление. Подождите.', PANEL_RESTARTING: 'Панель перезапускается после смены версии.',
  INTERRUPTED_REVIEW_REQUIRED: 'Операция была прервана. Автоматического повтора не было; проверьте состояние.',
  GENERATION_CHANGED_REVIEW_REQUIRED: 'Версия изменилась, но финальный результат операции не подтверждён. Проверьте состояние.',
};
const results = {
  NATIVE_HTTPS_PROXY_HANDOFF: 'Запрос подготовлен. Удалённый доступ требует указанных проверок; роутер не изменён.',
  REMOTE_REQUEST_FORGOTTEN: 'Запрос отменён. Native настройки роутера не изменялись.',
  SOURCE_RECOVERED: 'Прежние профили и источник восстановлены. VPN проверен.',HEALTHY: 'Проверка пройдена: прямое подключение и все VPN-профили работают.', HEALTH_FAILED: 'Проверка выявила недоступное подключение. Проверьте профили и интернет.',
  RUNNING: 'VPN запущен и проверен.', STOPPED: 'VPN остановлен. Назначения устройств сохранены.', ASSIGNED: 'Выбранное устройство переведено на VPN. Изменение сохранено и проверено.',
  NORMAL_PATH_RESTORED: 'Для устройства восстановлен сохранённый обычный путь.', APPLIED: 'Изменения применены.', UPDATED: 'Профили обновлены.', UNCHANGED: 'Изменений нет.',
  ENABLE: 'Автообновление подписки включено.', DISABLE: 'Автообновление подписки выключено.', UPDATE_AVAILABLE: 'Доступно обновление.', APPLIED_UPDATE: 'Обновление завершено.', ROLLED_BACK: 'Предыдущая версия восстановлена.'};
function text(tag, value, cls) { const node = document.createElement(tag); node.textContent = value; if (cls) node.className = cls; return node; }
function option(value, label) { const node = text('option', label); node.value = value; return node; }
function notice(message, error = false) { $('notice').textContent = message; $('notice').classList.toggle('error', error); $('notice').hidden = false; }
function showLogin() { $('login').hidden = false; $('vpn').hidden = $('updates').hidden = true; document.querySelector('nav').hidden = true; $('logout').hidden = $('footer').hidden = true; state.csrf = null; }
function showApp() { $('login').hidden = true; document.querySelector('nav').hidden = false; $('logout').hidden = $('footer').hidden = false; tab('vpn'); }
function tab(name) { for (const key of ['vpn', 'update']) { const active = key === name; $('tab-' + key).classList.toggle('selected', active); $('tab-' + key).setAttribute('aria-pressed', String(active)); } $('vpn').hidden = name !== 'vpn'; $('updates').hidden = name !== 'update'; }
async function api(path, body) {
  const options = {cache: 'no-store', credentials: 'same-origin', headers: {}};
  if (body !== undefined) { options.method = 'POST'; options.headers['Content-Type'] = 'application/json'; if (state.csrf) options.headers['X-CSRF-Token'] = state.csrf; options.body = JSON.stringify(body); }
  let response;
  try { response = await fetch(path, options); } catch (_) { throw new Error('CONNECTION_RETRY'); }
  const value = await response.json();
  if (!response.ok) { if (value.result === 'AUTH_REQUIRED') showLogin(); throw new Error(value.result || 'OPERATION_FAILED'); }
  return value;
}
function report(error) { $('source-recover').hidden = error.message !== 'SOURCE_RECOVERY_REQUIRED'; notice(errors[error.message] || (error.message === 'CONNECTION_RETRY' ? 'Панель временно недоступна. Если операция принята, она продолжит работу. Обновите страницу, чтобы узнать статус.' : 'Не удалось завершить операцию. Код: ' + error.message), true); }
function requestId() { const bytes = new Uint8Array(16); crypto.getRandomValues(bytes); return Array.from(bytes, x => x.toString(16).padStart(2, '0')).join(''); }
function lock(busy) { state.busy = busy; for (const button of document.querySelectorAll('main button, dialog button')) if (button.id !== 'logout' && !button.hasAttribute('data-close') && !button.closest('#confirm-dialog')) button.disabled = busy; if (!busy) { renderUpdate(); renderRemote(); } }
async function confirm(title, message) { $('confirm-title').textContent = title; $('confirm-description').textContent = message; const dialog = $('confirm-dialog'); dialog.returnValue = ''; dialog.showModal(); return new Promise(resolve => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), {once: true})); }
async function refresh() { state.snapshot = await api('/api/state'); $('source-recover').hidden = true; render(); }
function render() {
  const s = state.snapshot;
  $('runtime-text').textContent = s.running ? 'VPN работает' : 'VPN не подтверждён'; $('runtime-dot').classList.toggle('good', s.running);
  $('autostart').textContent = s.autostart ? 'Автозапуск включён' : 'Автозапуск выключен';
  $('start').hidden = s.running; $('restart').hidden = !s.running;
  $('profile-count').textContent = s.profiles.length + ' из 3';
  $('profiles').replaceChildren(...s.profiles.map(profile => { const row = text('div', '', 'profile-row'); row.append(text('span', profile.label), text('code', '127.0.0.1:' + profile.port)); return row; }));
  $('devices').replaceChildren(...s.devices.map(device => {
    const row = text('div', '', 'device-row'), label = text('div', device.label, 'device-name'), select = document.createElement('select');
    select.setAttribute('aria-label', 'Подключение: ' + device.label); select.append(option('normal', device.can_restore ? 'Обычный путь (сохранён)' : 'Обычный путь'));
    for (const profile of s.profiles) select.append(option(String(profile.slot), profile.label));
    select.value = device.slot ? String(device.slot) : 'normal';
    const button = text('button', 'Применить', 'primary'); button.disabled = s.native_result !== 'AVAILABLE';
    button.addEventListener('click', async () => { const normal = select.value === 'normal'; const normalPath = device.can_restore ? 'saved' : (normal || device.path === 'vpn' ? 'default' : 'current'); const detail = normalPath === 'default' ? ' Обычным путём для этого устройства будет основная политика роутера.' : ' Изменится только его назначение.'; if (!await confirm(normal ? 'Вернуть обычный путь?' : 'Включить VPN для устройства?', 'Устройство: ' + device.label + '.' + detail)) return; run(normal ? 'device.normal' : 'device.assign', normal ? {device: device.id, confirm: true, normal_path: normalPath} : {device: device.id, slot: Number(select.value), confirm: true, normal_path: normalPath}); });
    row.append(label, select, button); return row;
  }));
  $('native-note').hidden = s.native_result === 'AVAILABLE' && s.devices.length > 0;
  $('native-note').textContent = s.native_result === 'AVAILABLE' ? 'Зарегистрированные устройства не найдены в подтверждённом формате.' : errors[s.native_result] || 'Управление устройствами требует проверки возможностей роутера.';
  $('devices').hidden = s.devices.length === 0;
  const sub = s.subscription;
  $('subscription-status').textContent = sub.configured ? (sub.enabled ? 'Подписка · каждые 2 часа' : 'Подписка · автообновление выключено') : 'Подписка не настроена';
  $('schedule').hidden = !sub.configured; $('schedule-text').textContent = sub.enabled ? 'Автообновление включено: каждые 2 часа.' : 'Автообновление выключено.';
  $('schedule-toggle').textContent = sub.enabled ? 'Выключить автообновление' : 'Включить автообновление';
  renderRules('domains', s.direct_domains, 'domain'); renderRules('services', s.direct_services, 'service');
  $('service').replaceChildren(option('', 'Выберите сервис'), ...s.services.filter(name => !s.direct_services.includes(name)).map(name => option(name, name)));
  $('rollback-hint').textContent = s.rollback_available ? 'Доступно состояние на момент последнего обновления: версия, профили, подписка и исключения. Выбор подключения для устройств сохраняется отдельно.' : 'Сохранённого состояния пока нет. Можно проверить подключения; автоматический откат станет доступен после пакетного обновления.';
  $('restore').disabled = !s.rollback_available || state.busy; renderUpdate(); renderRemote();
}
const remoteBlockers = {
  REMOTE_REQUEST_REQUIRED: 'Нужен явный выбор облака, домена и native HTTPS.',
  EXACT_FIRMWARE_REMOTE_ACCEPTANCE_REQUIRED: 'Нужна приёмка этой операции для точной модели, сборки и версии RouterKit.',
  ROUTER_MODE_AND_CLOUD_COMPONENT_REQUIRED: 'Нужен режим «Роутер» и компонент облачных служб/CrazeDNS.',
  CLOUD_FIRMWARE_ELIGIBILITY_REQUIRED: 'Нужна проверка доступности CrazeDNS для этой прошивки.',
  CRAZEDNS_DOMAIN_AND_HTTPS_LISTENER_REQUIRED: 'Нужно подтвердить домен и внешний HTTPS listener.',
  UPSTREAM_CA_AND_HOSTNAME_VERIFICATION_UNPROVEN: 'Проверка CA и имени сертификата HTTPS upstream пока не подтверждена.',
  ROUTER_LOCAL_HTTPS_UPSTREAM_UNPROVEN: 'Доступ native proxy к HTTPS панели на самом роутере пока не подтверждён.',
  NATIVE_AUTH_LOGIN_POST_COOKIE_ACCEPTANCE_REQUIRED: 'Нужно проверить native вход, отдельный вход панели, POST, cookie и CSRF.',
  EXTERNAL_HOST_ORIGIN_ENROLLMENT_INACTIVE: 'Внешние Host/Origin ещё не активированы.',
  READBACK_SAVE_ROLLBACK_ACCEPTANCE_REQUIRED: 'Нужна приёмка read-back, сохранения и точного отката.',
  REMOTE_NATIVE_TRANSPORT_REQUIRED: 'Локальный native транспорт недоступен; нужен поддерживаемый программный путь.',
  REMOTE_NATIVE_SCHEMA_UNPROVEN: 'Форма native состояния не подтверждена. План не разрешает изменений.',
  REMOTE_STARTUP_STATE_DRIFT: 'Текущее и сохранённое native состояние различаются.',
  REMOTE_WEB_APPLICATION_CONFLICT: 'Приложение с этим именем уже имеет другие настройки. Автозамены нет.',
  NATIVE_ACCOUNT_PERMISSION_REQUIRED: 'Нужно проверить право http-proxy выбранной учётной записи; оно не ограничено одним приложением.',
  REMOTE_STATE_REVIEW_REQUIRED: 'Защищённый запрос требует проверки оператором. Локальный доступ сохранён.',
};
function renderRemote() {
  if (!state.snapshot) return;
  const saved = state.snapshot.remote_access || {requested: false};
  const remote = state.remotePlan && state.remotePlan.request_id === saved.request_id ? state.remotePlan : saved;
  $('remote-status').textContent = remote.requested ? 'Запрос сохранён. Удалённый доступ не настроен; локальная панель работает.' : 'Удалённый доступ не настроен. Локальная панель работает без CrazeDNS.';
  $('remote-blockers').replaceChildren(...(remote.blockers || []).map(code => text('li', remoteBlockers[code] || code)));
  $('remote-plan').hidden = $('remote-forget').hidden = !remote.request_id;
  $('remote-open').disabled = state.busy || Boolean(remote.request_id);
}
function renderRules(id, values, kind) { $(id).replaceChildren(...values.map(value => { const row = text('li', ''); row.append(text('span', value)); const button = text('button', '×'); button.setAttribute('aria-label', 'Удалить исключение ' + value); button.addEventListener('click', () => routing(kind, value, false)); row.append(button); return row; })); }
function renderUpdate() {
  if (!state.snapshot) return;
  const update = state.update || state.snapshot.update;
  const missing = !state.snapshot.update.production_channel_configured || update.result === 'TRUST_NOT_CONFIGURED';
  const available = update.result === 'UPDATE_AVAILABLE';
  $('update-title').textContent = missing ? 'Канал обновлений не настроен' : available ? 'Доступно обновление' : update.result === 'UNCHANGED' ? 'Установлена актуальная версия' : 'Проверка обновлений';
  $('update-description').textContent = missing ? 'Доверенный канал выпуска ещё не опубликован. Сейчас обновление через панель недоступно; установленная версия продолжает работать.' : available ? 'Можно установить проверенный пакет RouterKit и Xray. Настройки будут сохранены.' : 'Нажмите «Проверить», чтобы получить состояние доверенного канала.';
  $('version').textContent = 'RouterKit: ' + (state.snapshot.update.version || 'версия не определена') + (available ? ' → ' + update.version : '');
  $('apply-update').disabled = state.busy || missing || !available;
}
async function poll(identifier) {
  lock(true);
  for (;;) {
    let job;
    try { job = await api('/api/jobs/' + identifier); }
    catch (error) { if (error.message === 'AUTH_REQUIRED') { lock(false); return; } if (['CONNECTION_RETRY', 'BUSY', 'RECOVERY_REQUIRED', 'PANEL_RESTARTING'].includes(error.message)) { await new Promise(r => setTimeout(r, 2000)); continue; } lock(false); report(error); return; }
    if (job.state === 'queued' || job.state === 'running') { notice('Выполняется операция… Можно закрыть эту страницу.'); await new Promise(r => setTimeout(r, 1500)); continue; }
    localStorage.removeItem('routerkit-job'); lock(false);
    const value = job.result || {result: 'OPERATION_FAILED'};
    if (job.action === 'source.inspect' && job.state === 'complete') showSelection(value);
    if (job.action === 'remote.plan' && job.state === 'complete') state.remotePlan = value;
    if (job.action === 'remote.forget') state.remotePlan = null;
    if (job.action === 'update.check') state.update = value;
    if (job.action === 'update.apply' || job.action === 'update.rollback') { state.update = null; if (job.state === 'complete') { sessionStorage.setItem('routerkit-completed', job.action); notice('Операция завершена. Подключаемся к обновлённой панели…'); await new Promise(r => setTimeout(r, 2500)); location.reload(); return; } }
    notice(errors[value.result] || results[value.result] || (job.state === 'complete' ? 'Операция завершена.' : 'Операция не завершена. Код: ' + value.result), job.state === 'failed');
    try { await refresh(); } catch (error) { report(error); }
    return;
  }
}
async function run(action, params = {}) {
  if (state.busy) return;
  const identifier = requestId(); localStorage.setItem('routerkit-job', identifier); lock(true);
  try { await api('/api/jobs', {request_id: identifier, action, params}); await poll(identifier); }
  catch (error) { lock(false); if (error.message !== 'CONNECTION_RETRY') localStorage.removeItem('routerkit-job'); report(error); }
}
function routing(kind, value, add) { const params = {add_domains: [], remove_domains: [], add_services: [], remove_services: []}; params[(add ? 'add_' : 'remove_') + (kind === 'domain' ? 'domains' : 'services')] = [value]; return run('routing.change', params); }
function openSource(kind) { state.sourceNodes = null; state.sourceKind = kind; $('source-title').textContent = kind === 'json' ? 'Импорт JSON' : 'Защищённая подписка'; $('json-input').hidden = kind !== 'json'; $('https-input').hidden = kind !== 'https'; $('selection-form').hidden = true; $('source-form').hidden = false; $('source-url').value = ''; $('json-file').value = ''; $('source-dialog').showModal(); }
function showSelection(value) {
  state.sourceNodes = value; state.sourceKind = value.kind || state.sourceKind;
  $('selections').replaceChildren(...value.slots.map(slot => { const box = document.createElement('div'), label = text('label', 'Профиль ' + slot.slot + ' · порт ' + slot.port), select = document.createElement('select'); select.dataset.slot = slot.slot; select.required = true; select.id = 'slot-' + slot.slot; label.htmlFor = select.id; select.append(option('', 'Выберите узел'), ...value.nodes.map(node => option(node.index, 'Узел ' + node.index + ' · ' + node.network + ' / ' + node.security))); box.append(label, select); return box; }));
  $('source-form').hidden = true; $('selection-form').hidden = false; $('enroll-label').hidden = state.sourceKind !== 'https'; $('enroll').checked = Boolean(state.snapshot.subscription.configured); $('enroll').disabled = Boolean(state.snapshot.subscription.configured); $('enroll-label').lastChild.textContent = state.snapshot.subscription.configured ? ' Обновить источник и привязки действующей подписки' : ' Сохранить как источник подписки';
  if (!$('source-dialog').open) $('source-dialog').showModal();
}
$('tab-vpn').addEventListener('click', () => tab('vpn')); $('tab-update').addEventListener('click', () => tab('update'));
$('login-form').addEventListener('submit', async event => { event.preventDefault(); const password = $('password').value; $('password').value = ''; try { const result = await api('/api/login', {password}); state.csrf = result.csrf; showApp(); await refresh(); const pending = localStorage.getItem('routerkit-job'); if (pending) poll(pending); } catch (error) { report(error); } });
$('logout').addEventListener('click', async () => { try { await api('/api/logout', {}); showLogin(); notice('Вы вышли из панели. Фоновая операция, если она запущена, продолжает работу.'); } catch (error) { report(error); } });
$('source-recover').addEventListener('click', async () => { if (await confirm('Восстановить прерванный импорт?', 'Вернутся прежние профили и защищённый источник. VPN будет перезапущен и проверен. Прерванный импорт повторяться не будет.')) await run('source.recover', {confirm: true}); });
$('refresh').addEventListener('click', () => refresh().catch(report));
for (const button of document.querySelectorAll('[data-action]')) button.addEventListener('click', () => run(button.dataset.action));
$('stop').addEventListener('click', async () => { if (await confirm('Остановить VPN?', 'Все устройства, назначенные на VPN-профили, потеряют этот путь до запуска Xray. Их назначения устройств сохранятся. Обычные устройства продолжат использовать свой путь.')) run('vpn.stop', {confirm: true}); });
$('apply-update').addEventListener('click', async () => { if (await confirm('Установить обновление?', 'VPN ненадолго прервётся. Панель перезапустится; операция продолжится даже при закрытии страницы.')) run('update.apply', {confirm: true}); });
$('restore').addEventListener('click', async () => { if (await confirm('Восстановить сохранённое состояние?', 'Будут восстановлены код, Xray, конфигурация, подписка и расписание на момент сохранённого обновления. Более поздние настройки в этой границе могут быть заменены. Выбор подключения для устройств не изменятся.')) run('update.rollback', {confirm: true}); });
$('import').addEventListener('click', () => openSource('json')); $('subscription').addEventListener('click', () => openSource('https'));
for (const button of document.querySelectorAll('[data-close]')) button.addEventListener('click', () => button.closest('dialog').close());
$('remote-open').addEventListener('click', () => { $('remote-form').reset(); $('remote-dialog').showModal(); });
$('remote-form').addEventListener('submit', async event => {
  event.preventDefault();
  const params = {external_origin: $('remote-origin').value, native_user: $('remote-user').value, consent: {cloud: $('remote-cloud-consent').checked, domain: $('remote-domain-consent').checked, native_https: $('remote-native-consent').checked}, confirm: true};
  if (!await confirm('Сохранить запрос на удалённый доступ?', 'Адрес: ' + params.external_origin + '. Запрос выбирает дополнительный scope; сейчас он не включает облако, проброс или native доступ.')) return;
  $('remote-dialog').close(); $('remote-form').reset(); state.remotePlan = null; await run('remote.request', params);
});
$('remote-plan').addEventListener('click', () => run('remote.plan', {request_id: state.snapshot.remote_access.request_id}));
$('remote-forget').addEventListener('click', async () => { if (await confirm('Отменить запрос?', 'Будут удалены только сохранённый запрос и его план. Это не отключает native доступ, настроенный вне RouterKit.')) await run('remote.forget', {request_id: state.snapshot.remote_access.request_id, confirm: true}); });
$('source-form').addEventListener('submit', async event => { event.preventDefault(); let source; if (state.sourceKind === 'json') { const file = $('json-file').files[0]; if (!file || file.size > 2000000) { notice('Выберите JSON-файл размером до 2 МБ.', true); return; } source = await file.text(); $('json-file').value = ''; } else { source = $('source-url').value; $('source-url').value = ''; } await run('source.inspect', {kind: state.sourceKind, source}); });
$('selection-form').addEventListener('submit', async event => { event.preventDefault(); const selection = [...$('selections').querySelectorAll('select')].map(select => ({slot: Number(select.dataset.slot), choice: Number(select.value)})); if (new Set(selection.map(x => x.choice)).size !== selection.length) { notice('Для каждого профиля нужен отдельный узел.', true); return; } $('source-dialog').close(); await run('source.apply', {candidate_id: state.sourceNodes.candidate_id, selection, confirm: true, enroll: state.sourceKind === 'https' && $('enroll').checked}); });
$('schedule-toggle').addEventListener('click', async () => { const enabled = state.snapshot.subscription.enabled; if (!enabled && !await confirm('Включить автообновление подписки?', 'RouterKit сначала проверит источник и профили, затем будет обновлять их каждые 2 часа.')) return; run(enabled ? 'subscription.disable' : 'subscription.enable', enabled ? {} : {confirm: true}); });
$('domain-form').addEventListener('submit', async event => { event.preventDefault(); const value = $('domain').value.trim(); $('domain').value = ''; await routing('domain', value, true); });
$('service-form').addEventListener('submit', async event => { event.preventDefault(); if ($('service').value) await routing('service', $('service').value, true); });
(async () => { try { const session = await api('/api/session'); state.csrf = session.csrf; showApp(); await refresh(); const completed = sessionStorage.getItem('routerkit-completed'); if (completed) { sessionStorage.removeItem('routerkit-completed'); notice(completed === 'update.rollback' ? 'Предыдущее рабочее состояние восстановлено.' : 'Обновление завершено. Панель работает на принятой версии.'); tab('update'); } const pending = localStorage.getItem('routerkit-job'); if (pending) await poll(pending); } catch (error) { if (error.message !== 'AUTH_REQUIRED') report(error); } })();
