const el = id => document.getElementById(id);
const panel = el('window');
const roles = {
  ADMIN: ['Администратор', 'Вы можете управлять категориями и товарами, создавать и просматривать все заказы.'],
  OPERATOR: ['Оператор', 'Вы можете создавать заказы и просматривать заказы всех покупателей.'],
  USER: ['Покупатель', 'Вам доступны каталог десертов и ваши заказы.']
};

async function api(path, options = {}) {
  const res = await fetch('/api/v1/' + path, {cache: 'no-store', ...options});
  if (!res.ok) {
    const error = new Error('Запрос не выполнен');
    error.status = res.status;
    throw error;
  }
  return (await res.json()).data;
}

function showError(error) {
  el('error').textContent = ({
    401: 'Неверная почта или пароль. Проверьте данные и попробуйте ещё раз.',
    422: 'Проверьте формат почты и пароля.',
    429: 'Слишком много запросов. Повторите через минуту.'
  })[error.status] || 'Сервер не отвечает. Попробуйте ещё раз.';
}

function showPassword(visible) {
  el('password').type = visible ? 'text' : 'password';
  el('eye').setAttribute('aria-label', visible ? 'Скрыть пароль' : 'Показать пароль');
}

function display(account) {
  el('error').textContent = '';
  el('login').hidden = !!account;
  el('profile').hidden = !account;
  el('label').textContent = account ? 'Кабинет' : 'Войти';
  el('title').textContent = account ? 'Личный кабинет' : 'Вход в личный кабинет';
  el('who').textContent = account ? roles[account.role][0] : '';
  el('address').textContent = account ? account.email : '';
  el('access').textContent = account ? roles[account.role][1] : '';
  if (account) {
    el('login').reset();
    showPassword(false);
    if (panel.open) el('logout').focus();
  }
}

let revision = 0;
async function refresh() {
  const current = ++revision;
  try {
    const account = await api('account');
    if (current === revision) display(account);
  } catch (err) {
    if (current !== revision) return;
    if (err.status === 401) display(null);
    else if (panel.open) showError(err);
  }
}

function openPanel() {
  panel.showModal();
  refresh();
}
el('open').onclick = openPanel;
el('close').onclick = () => panel.close();
panel.onclose = () => {
  el('login').reset();
  showPassword(false);
  el('error').textContent = '';
  if (location.pathname === '/login') history.replaceState(null, '', '/');
};
el('eye').onclick = () => showPassword(el('password').type === 'password');

el('login').onsubmit = async event => {
  event.preventDefault();
  revision++;
  el('submit').disabled = true;
  el('submit').textContent = 'Входим…';
  el('error').textContent = '';
  try {
    const account = await api('auth/login', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({email: el('email').value.trim(), password: el('password').value})
    });
    display(account);
  } catch (err) {
    showError(err);
    el('password').select();
  } finally {
    el('submit').disabled = false;
    el('submit').textContent = 'Войти';
  }
};

el('logout').onclick = async () => {
  revision++;
  el('logout').disabled = true;
  try {
    await api('auth/logout', {method: 'POST'});
    display(null);
    el('email').focus();
  } catch (err) {
    showError(err);
  } finally {
    el('logout').disabled = false;
  }
};

async function catalog() {
  const list = el('products');
  try {
    const products = await api('products');
    list.textContent = products.length ? '' : 'Скоро добавим десерты в меню.';
    for (const product of products) {
      const card = document.createElement('article');
      const title = document.createElement('h3');
      title.textContent = product.name;
      const description = document.createElement('p');
      description.textContent = product.description || 'Ручная работа';
      const price = document.createElement('strong');
      price.textContent = product.is_available
        ? Number(product.price).toFixed(2) + ' BYN · ' + product.weight_grams + ' г'
        : 'Временно нет в наличии';
      card.append(title, description, price);
      list.append(card);
    }
  } catch {
    list.textContent = 'Меню временно недоступно.';
  }
}

if (location.pathname === '/login') openPanel();
else refresh();
catalog();
el('callback').onclick = () => {
  el('notice').textContent = 'Демонстрация формы. Заявка не отправлена.';
};
