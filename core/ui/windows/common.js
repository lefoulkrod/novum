// What all files here use. This one uses none of them, so it is always the first to run.

export const { $, el, icon, post, mac, menu, popup, closeMenu, recovery, recoveryItems, placeRescue, asked } = window.index;     // from index.html
export const stage = $("#stage");
// Where the Secrets window is, with the look that this page has now. more is what to open it for. See setup.js
export const secretsAt = (more = {}) => `${location.protocol}//${location.hostname}:${+location.port + 11}/#${getComputedStyle(document.documentElement).colorScheme}&${new URLSearchParams(more)}`;
// What more than one file changes. Everything else is changed only by the file that declares it, and the others can only read it.
export const state = {
  layout: null,         // the tree. See tree.js
  front: null,          // the view that a phone shows
  current: null,        // the view that the user is in. The keys are for this one
};
