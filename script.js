const body = document.body;
const sky = document.getElementById('sky');
const density = Number(body.dataset.emojiDensity || 0.012);
const emojiSet = ['🤡', '🎪'];

function spawnEmoji() {
  if (!sky) return;
  const el = document.createElement('span');
  el.className = 'emoji';
  el.textContent = emojiSet[Math.floor(Math.random() * emojiSet.length)];
  el.style.left = Math.random() * 100 + 'vw';
  const size = 14 + Math.random() * 26;
  el.style.fontSize = size + 'px';
  el.style.animationDuration = (6 + Math.random() * 8) + 's, ' + (1.8 + Math.random() * 2.8) + 's';
  el.style.animationDelay = '0s, ' + (Math.random() * 1.4) + 's';
  el.style.opacity = (0.45 + Math.random() * 0.45).toFixed(2);
  sky.appendChild(el);
  el.addEventListener('animationend', () => el.remove());
}

const interval = Math.max(90, Math.round(1000 / Math.max(density, 0.001)));
setInterval(spawnEmoji, interval);
for (let i = 0; i < 8; i++) setTimeout(spawnEmoji, i * 180);

document.querySelectorAll('[data-fade]').forEach(link => {
  link.addEventListener('click', (e) => {
    const href = link.getAttribute('href');
    if (!href || href.startsWith('#')) return;
    e.preventDefault();
    body.classList.remove('page-enter');
    body.classList.add('fade-out');
    setTimeout(() => { window.location.href = href; }, 240);
  });
});

const secretOpen = document.getElementById('secretOpen');
const secretModal = document.getElementById('secretModal');
const secretClose = document.getElementById('secretClose');
const secretSubmit = document.getElementById('secretSubmit');
const secretInput = document.getElementById('secretInput');

function openSecret() {
  if (!secretModal || !secretInput) return;
  secretModal.classList.add('show');
  secretModal.setAttribute('aria-hidden', 'false');
  setTimeout(() => secretInput.focus(), 30);
}
function closeSecret() {
  if (!secretModal || !secretInput) return;
  secretModal.classList.remove('show');
  secretModal.setAttribute('aria-hidden', 'true');
  secretInput.value = '';
}
secretOpen?.addEventListener('click', openSecret);
secretClose?.addEventListener('click', closeSecret);
secretModal?.addEventListener('click', (e) => {
  if (e.target === secretModal) closeSecret();
});
secretInput?.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') secretSubmit?.click();
  if (e.key === 'Escape') closeSecret();
});
secretSubmit?.addEventListener('click', async () => {
  const pwd = secretInput.value.trim();
  if (!pwd) return;
  const form = new FormData();
  form.append('password', pwd);
  const res = await fetch('/mod-login', { method: 'POST', body: form });
  if (res.ok) {
    closeSecret();
    window.location.reload();
  } else {
    secretInput.value = '';
    secretInput.placeholder = 'неверный пароль';
  }
});
