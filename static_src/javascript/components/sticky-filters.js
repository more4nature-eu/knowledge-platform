// Marks the listing filters as stuck, and folds them on small screens without moving the page.
// With data-sticky-after, marks the title banner as stuck once that title scrolls under the header
class StickyFilters {
  static selector() {
    return '[data-sticky-filters]';
  }

  constructor(node) {
    this.node = node;
    this.header = node.querySelector('.sticky-filters-header');
    this.toggle = node.querySelector('[data-sticky-filters-toggle]');
    this.stuck = false;
    this.after = node.dataset.stickyAfter ? document.getElementById(node.dataset.stickyAfter) : null;

    this.sentinel = document.createElement('div');
    this.sentinel.setAttribute('aria-hidden', 'true');
    node.before(this.sentinel);

    if (this.toggle) {
      this.toggle.addEventListener('click', () => this.setOpen(!node.classList.contains('is-open')));
    }

    let scheduled = false;
    const onScroll = () => {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(() => {
        scheduled = false;
        this.update();
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    this.update();
  }

  update() {
    let stuck;
    if (this.after) {
      const headerOffset = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-offset')) || 0;
      stuck = this.after.getBoundingClientRect().bottom < headerOffset;
    } else {
      const top = parseFloat(getComputedStyle(this.node).top) || 0;
      stuck = this.sentinel.getBoundingClientRect().top < top;
    }
    if (stuck === this.stuck) return;

    this.stuck = stuck;
    if (stuck) this.unstuckHeight = this.node.offsetHeight;
    this.node.classList.toggle('is-stuck', stuck);
    this.header.setAttribute('aria-hidden', stuck ? 'false' : 'true');
    if (this.toggle) this.toggle.tabIndex = stuck ? 0 : -1;
    if (!stuck) this.setOpen(false);
    this.compensate();
  }

  compensate() {
    const missing = this.stuck ? this.unstuckHeight - this.node.offsetHeight : 0;
    this.sentinel.style.height = `${Math.max(0, missing)}px`;
  }

  setOpen(open) {
    this.node.classList.toggle('is-open', open);
    if (this.toggle) this.toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    this.compensate();
  }
}

export default StickyFilters;
