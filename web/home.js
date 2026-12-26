// The local Studio opens with Purchase Replay, so the map has an address of its own. web/server.py serves this file in place of site/home.js.
export const home = './map';

/** The missions and these labs run here. The other stops are on the public site, where the browser keeps another progress. */
const LABS = ['simulator', 'streaming', 'resilience', 'reliability', 'analytics', 'modeling', 'operations', 'architecture', 'whiteboard', 'technical', 'atlas'];
export const offered = stop => stop.kind === 'mission' || LABS.includes(stop.page);
