const dialog = document.querySelector('#download-dialog');
document.querySelectorAll('[data-download]').forEach(button => button.addEventListener('click', () => dialog.showModal()));
document.querySelector('.dialog-close').addEventListener('click', () => dialog.close());
dialog.addEventListener('click', event => { if (event.target === dialog) { const rect = dialog.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close(); } });
const views = {
 home: { heading: "Let's play.", label: 'THE WORLD IS YOURS', description: 'Big adventures. Right at home.', action: "Let's play", image: 'minecraft-landscape.png', title: '', chip: 'BEDROCK EDITION' },
 worlds: { heading: 'Your worlds.', label: 'YOUR STORY STARTS HERE', description: 'Familiar places. Unfinished adventures. All yours.', action: 'Explore Blockintosh', image: 'worlds.png', title: 'A world to come home to.', chip: 'WORLDS & PROFILES' },
 addons: { heading: 'Make it yours.', label: 'A LITTLE MORE POSSIBILITY', description: 'Your favorite packs. Your own way to play.', action: 'Explore Blockintosh', image: 'addons.png', title: 'Outside the blocks.', chip: 'ADD-ONS & PACKS' }
};
document.querySelectorAll('[data-tab]').forEach(button => button.addEventListener('click', () => {
 const key = button.dataset.tab, view = views[key];
 document.querySelectorAll('.rail-button[data-tab]').forEach(rail => { rail.classList.toggle('active', rail.dataset.tab === key); rail.setAttribute('aria-pressed', rail.dataset.tab === key); });
 document.querySelector('#preview-heading').textContent = view.heading;
 document.querySelector('#game-label').textContent = view.label;
 document.querySelector('#game-description').textContent = view.description;
 document.querySelector('#play-label').textContent = view.action;
 document.querySelector('#preview-panel').style.backgroundImage = `url(assets/${view.image})`;
 document.querySelector('#minecraft-logo').hidden = key !== 'home';
 document.querySelector('#game-title').hidden = key === 'home';
 document.querySelector('#game-title').textContent = view.title;
 document.querySelector('#edition-chip').innerHTML = `<span class="status-dot"></span> ${view.chip}`;
}));
const observer = new IntersectionObserver(entries => entries.forEach(entry => { if(entry.isIntersecting) { entry.target.classList.add('in-view'); observer.unobserve(entry.target); } }), {threshold: .08});
document.querySelectorAll('.features,.native-section,.faq,.download-section').forEach(section => observer.observe(section));
