// Exercise the public/private release boundary without a browser dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, 'dist/app.js'), 'utf8');
const helper = source.slice(source.indexOf('function safeURL('), source.indexOf('async function fetchFile('));
assert(helper.startsWith('function safeURL('));
const context = vm.createContext({URL, location: new URL('https://blockintosh.multision.dev/'), feedURL: new URL('https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/appcast.xml')});
vm.runInContext(helper, context);
for (const value of [
  'https://github.com/multision/blockintosh-releases/releases/download/v0.6.5-beta.52/Blockintosh-0.6.5-build52.zip',
  'https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/Blockintosh-0.6.5-build52.html',
  'https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/Blockintosh-0.6.5-build52.json',
]) assert(context.safeURL(value), value);
for (const value of [
  'https://github.com/multision/BedrockOnMacOS/releases/download/v1/private.zip',
  'https://github.com/multision/blockintosh-releases/tree/main',
  'https://github.com/another-owner/blockintosh-releases/releases/download/v1/app.zip',
  'https://raw.githubusercontent.com/multision/BedrockOnMacOS/main/private.rs',
  'https://raw.githubusercontent.com/multision/blockintosh-releases/main/README.md',
  'https://user:token@github.com/multision/blockintosh-releases/releases/download/v1/app.zip',
  'javascript:alert(1)', 'http://github.com/multision/blockintosh-releases/releases/download/v1/app.zip',
]) assert.equal(context.safeURL(value), null, value);
console.log('Public release assets and notes allowed; private repo, credentialed, and unsafe URLs rejected.');
