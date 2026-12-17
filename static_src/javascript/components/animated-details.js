// Opens and closes a <details> with its content sliding in and out
class AnimatedDetails {
  static selector() {
    return '[data-animated-details]';
  }

  constructor(details) {
    this.details = details;
    this.content = details.querySelector('[data-animated-details-content]');
    this.animation = null;
    details.dataset.state = details.open ? 'open' : 'closed';

    details.querySelector('summary').addEventListener('click', (event) => {
      if (event.defaultPrevented) return;
      event.preventDefault();
      this.toggle();
    });
  }

  toggle() {
    const opening = this.details.dataset.state !== 'open';
    this.details.dataset.state = opening ? 'open' : 'closed';

    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      this.details.open = opening;
      return;
    }

    const from = this.details.open ? this.content.offsetHeight : 0;
    this.details.open = true;
    const to = opening ? this.content.scrollHeight : 0;

    if (this.animation) this.animation.cancel();
    this.content.style.overflow = 'hidden';
    this.animation = this.content.animate(
      [
        { height: `${from}px`, opacity: opening ? 0 : 1 },
        { height: `${to}px`, opacity: opening ? 1 : 0 },
      ],
      { duration: 300, easing: 'ease-in-out' },
    );
    this.animation.onfinish = () => {
      this.details.open = opening;
      this.content.style.overflow = '';
      this.animation = null;
    };
  }
}

export default AnimatedDetails;
