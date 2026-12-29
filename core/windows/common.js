// What all files here use. This one uses none of them, so it is always the first to run.

export const { $, el, icon, post, mac, menu, popup, closeMenu, recovery, recoveryItems, placeRescue, asked } = window.index;     // from index.html
export const stage = $("#stage");
// What more than one file changes. Everything else is changed only by the file that declares it, and the others can only read it.
export const state = {
  layout: null,         // the tree. See tree.js
  big: null,            // the view that fills the page for now
  front: null,          // the view that a phone shows
  current: null,        // the view that the user is in. The keys are for this one
};
