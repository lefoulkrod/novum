fixed: A view that did not load whole, because the network changed, stayed broken when that happened again within ten seconds, also in another view. Now each view tries up to five times by itself.
