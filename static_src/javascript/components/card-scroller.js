// A row of cards that scrolls sideways, with previous/next arrows that move it one card at a time
class CardScroller {
  static selector() {
    return '[data-card-scroller]';
  }

  constructor(node) {
    this.track = node.querySelector('[data-card-scroller-track]');
    this.previousButton = node.querySelector('[data-card-scroller-previous]');
    this.nextButton = node.querySelector('[data-card-scroller-next]');
    this.reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

    this.previousButton.addEventListener('click', () => this.scrollByCard(-1));
    this.nextButton.addEventListener('click', () => this.scrollByCard(1));
    this.track.addEventListener('scroll', () => this.updateButtons(), { passive: true });
    window.addEventListener('resize', () => this.updateButtons());
    this.updateButtons();
  }

  scrollByCard(direction) {
    const card = this.track.firstElementChild;
    if (!card) return;
    const gap = parseFloat(getComputedStyle(this.track).columnGap) || 0;
    this.track.scrollBy({
      left: direction * (card.offsetWidth + gap),
      behavior: this.reducedMotion.matches ? 'auto' : 'smooth',
    });
  }

  // Only show an arrow when there is something to scroll to in that direction
  updateButtons() {
    const maxScroll = this.track.scrollWidth - this.track.clientWidth;
    // Allow a pixel of slack, since scroll positions can be fractional
    this.previousButton.hidden = this.track.scrollLeft <= 1;
    this.nextButton.hidden = this.track.scrollLeft >= maxScroll - 1;
  }
}

export default CardScroller;
