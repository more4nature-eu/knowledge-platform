// Legend in the bottom right corner: open on large screens unless the visitor closed it before
class PageLegend {
  static selector() {
    return '[data-page-legend]';
  }

  constructor(node) {
    this.node = node;
    this.panel = node.querySelector('[data-page-legend-panel]');
    this.openButton = node.querySelector('[data-page-legend-open]');
    this.closeButton = node.querySelector('[data-page-legend-close]');
    this.storageKey = `page-legend:${node.dataset.pageLegend}`;

    this.openButton.addEventListener('click', () => this.setOpen(true, true));
    this.closeButton.addEventListener('click', () => this.setOpen(false, true));
    node.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && node.classList.contains('is-open')) this.setOpen(false, true);
    });

    const stored = this.readState();
    const open = stored ? stored === 'open' : window.matchMedia('(width >= 48rem)').matches;
    this.setOpen(open, false);
  }

  setOpen(open, byVisitor) {
    this.node.classList.toggle('is-open', open);
    this.openButton.setAttribute('aria-expanded', open ? 'true' : 'false');
    this.panel.inert = !open;
    if (!byVisitor) return;

    this.saveState(open ? 'open' : 'closed');
    (open ? this.closeButton : this.openButton).focus();
  }

  readState() {
    try {
      return localStorage.getItem(this.storageKey);
    } catch {
      return null;
    }
  }

  saveState(state) {
    try {
      localStorage.setItem(this.storageKey, state);
    } catch {}
  }
}

export default PageLegend;
