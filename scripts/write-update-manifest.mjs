import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { stat, writeFile } from 'node:fs/promises';
import path from 'node:path';

const [version, installerArgument, manifestArgument] = process.argv.slice(2);

if (!/^\d+\.\d+\.\d+$/.test(version ?? '')) {
  throw new Error('Version must use the MAJOR.MINOR.PATCH format.');
}

if (!installerArgument || !manifestArgument) {
  throw new Error('Pass the installer path and output manifest path.');
}

const installerPath = path.resolve(installerArgument);
const manifestPath = path.resolve(manifestArgument);
const installerName = path.basename(installerPath);
const expectedName = `knowme-${version}-stable-windows-x64.nsis.exe`;

if (installerName !== expectedName) {
  throw new Error(`Expected installer named ${expectedName}.`);
}

const installerSize = (await stat(installerPath)).size;
const digest = createHash('sha512');

for await (const chunk of createReadStream(installerPath)) {
  digest.update(chunk);
}

const sha512 = digest.digest('base64');
const releaseDate = new Date().toISOString();
const manifest = [
  `version: ${version}`,
  'files:',
  `  - url: ${installerName}`,
  `    sha512: ${sha512}`,
  `    size: ${installerSize}`,
  `path: ${installerName}`,
  `sha512: ${sha512}`,
  `releaseDate: ${releaseDate}`,
  '',
].join('\n');

await writeFile(manifestPath, manifest, 'utf8');
console.log(`Wrote ${manifestPath} for ${installerName}.`);
