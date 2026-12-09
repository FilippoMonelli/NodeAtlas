// Sections that optional features add to the node inspector (config/features.py on the server).
// A feature registers { applies(node, store), render(node, ctx) } before the inspector is created;
// the core never imports a feature's modules itself.

export const nodeSections = [];

export function addNodeSection(section) {
  nodeSections.push(section);
}
