// NodeAtlas project site: language switch and the "Copy" button of the install snippet.
const root = document.documentElement;

document.getElementById('langBtn').addEventListener('click', () => {
  const lang = root.lang === 'it' ? 'en' : 'it';
  root.lang = lang;
  try {
    localStorage.setItem('na-lang', lang);
  } catch {
    // storage unavailable (private mode): the choice lasts for this page only
  }
});

for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).innerText);
    button.classList.add('done');
    setTimeout(() => button.classList.remove('done'), 1500);
  });
}
