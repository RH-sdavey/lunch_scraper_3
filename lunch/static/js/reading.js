// Plays each day's reading as it scrolls into view, and ties every dish to the lines it came from.
const parts = document.querySelectorAll('.part');

if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
  const watcher = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      target.classList.remove('unread');
      watcher.unobserve(target);
    }
  }, { rootMargin: '0px 0px -18% 0px' });
  for (const part of parts) {
    part.classList.add('unread');
    part.getBoundingClientRect(); // settle the dark state first, so that lighting up is a transition
    watcher.observe(part);
  }
}

for (const part of parts) {
  const point = (dish) => {
    part.classList.toggle('pointing', dish !== undefined);
    for (const piece of part.querySelectorAll('[data-dish]')) {
      piece.classList.toggle('on', piece.dataset.dish === dish);
    }
  };
  part.addEventListener('pointerover', (event) => point(event.target.closest('[data-dish]')?.dataset.dish));
  part.addEventListener('pointerleave', () => point(undefined));
}
