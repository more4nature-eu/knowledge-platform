import ThemeToggle from "./components/theme-toggle";
import HeaderSearchPanel from "./components/header-search-panel";
import MobileMenu from "./components/mobile-menu";
import SkipLink from './components/skip-link';
import Carousel from './components/carousel';
import CardScroller from './components/card-scroller';
import LanguageDropdown from "./components/language-dropdown";
import PageExportMenu from "./components/page-export-menu";
import AccordionToggle from './components/accordion-toggle';
import TableCellModal from './components/table-cell-modal';
import CaseListingMap from './components/case-listing-map';
import StickyFilters from './components/sticky-filters';
import AnimatedDetails from './components/animated-details';

import 'tom-select/dist/css/tom-select.css';

import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

// main.css is imported last always to override
import '../css/main.css';

import TomSelect from 'tom-select';

import tippy from "tippy.js";
import "tippy.js/dist/tippy.css";

let lastScrollPosition = 0;

function initComponent(ComponentClass) {
    const items = document.querySelectorAll(ComponentClass.selector());
    items.forEach((item) => new ComponentClass(item));
}

function initTooltips() {
    const options = {
        allowHTML: true,
        interactive: true,
        theme: 'm4n-tooltip'
    };
    const triggers = [...document.querySelectorAll("[data-tippy-content]")];
    tippy(triggers.filter((trigger) => !trigger.closest("summary")), options);

    // Inside a collapsible header, a tap is a click on the header, which toggles the section
    // instead of showing the tooltip: open these on click too, without toggling the section,
    // and keep the tooltip out of the header so tapping it doesn't toggle the section either
    const summaryTriggers = triggers.filter((trigger) => trigger.closest("summary"));
    summaryTriggers.forEach((trigger) => {
        trigger.addEventListener("click", (event) => event.preventDefault());
    });
    tippy(summaryTriggers, {
        ...options,
        trigger: "mouseenter focus click",
        appendTo: () => document.body,
    });
}

function initTagSelects() {
  try {
    const select = new TomSelect('#tags', {
        plugins: {
            remove_button: {
                title: 'Remove'
            }
        },

        create: false,
        maxOptions: 1000,
        persist: false,
        placeholder: 'Search tags...',
        closeAfterSelect: true,
    });
  } catch (error) {
    console.log("No tags");
  }
}

// Function to highlight text based on query param
// Based on material for mkdocs template code
function highlightTextFromFragment() {
  const params = new URLSearchParams(window.location.search);
  const searchText = params.get('query');
  if (!searchText) return;

  const contentElement = document.getElementById('main-content');
  if (!contentElement) return;

  highlightInTextNodes(contentElement, searchText);
  propagateQueryToLinks(searchText, "article-card");
}

// Recursively walk text nodes and highlights matches
function highlightInTextNodes(root, searchText) {
  const regex = new RegExp(searchText, "gi");

  const walker = document.createTreeWalker(
    root,
    NodeFilter.SHOW_TEXT,
    {
      acceptNode(node) {
        // Skip empty or whitespace-only nodes
        if (!node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;

        // Skip text inside script/style tags
        const parent = node.parentNode;
        if (["SCRIPT", "STYLE", "MARK"].includes(parent.nodeName)) {
          return NodeFilter.FILTER_REJECT;
        }

        // Skip text inside elements that opt out (eg. page banners)
        if (parent.closest("[data-no-highlight]")) {
          return NodeFilter.FILTER_REJECT;
        }

        return NodeFilter.FILTER_ACCEPT;
      }
    }
  );

    const nodesToProcess = [];

    while (walker.nextNode()) {
        nodesToProcess.push(walker.currentNode);
    }

    nodesToProcess.forEach(node => {
        const text = node.nodeValue;

        if (!regex.test(text)) return;

        const span = document.createElement("span");
        span.innerHTML = text.replace(regex, "<mark>$&</mark>");

        node.parentNode.replaceChild(span, node);
    });
}

// Adds query param to links of a given class
function propagateQueryToLinks(searchText, className) {
    const links = document.querySelectorAll(`a.${className}`);

    links.forEach(link => {
        const url = new URL(link.href, window.location.origin);
        // Only internal pages highlight the query, leave external resources untouched
        if (url.origin !== window.location.origin) return;
        url.searchParams.set("query", searchText);
        link.href = url.toString();
    });
}

document.addEventListener('DOMContentLoaded', () => {
  initComponent(ThemeToggle);
  initComponent(ThemeToggle);
  initComponent(SkipLink);
  initComponent(HeaderSearchPanel);
  initComponent(MobileMenu);
  initComponent(Carousel);
  initComponent(CardScroller);
  initComponent(LanguageDropdown);
  initComponent(PageExportMenu);
  initComponent(AccordionToggle);
  initComponent(TableCellModal);
  initComponent(CaseListingMap);
  initComponent(StickyFilters);
  initComponent(AnimatedDetails);
  highlightTextFromFragment();
  initTagSelects();
  initTooltips();
});

function setHeaderOffset(visible) {
  const header = document.querySelector('header');
  header.style.transform = visible ? 'translateY(0)' : 'translateY(-100%)';
  document.documentElement.style.setProperty('--header-offset', visible ? `${header.offsetHeight}px` : '0px');
}

document.addEventListener('DOMContentLoaded', () => setHeaderOffset(true));

window.addEventListener('scroll', function() {
  const currentScrollPosition = window.pageYOffset;

  if (currentScrollPosition > lastScrollPosition) {
    // Scrolling down
    setHeaderOffset(false); // Hide the header
  } else if (currentScrollPosition < (lastScrollPosition - 5) ) {
    // Scrolling up
    setHeaderOffset(true); // Show the header
  }

  if (currentScrollPosition < 50) {
    setHeaderOffset(true); // Show the header
  }

  lastScrollPosition = currentScrollPosition <= 0 ? 0 : currentScrollPosition; ; // Update last scroll position
});

