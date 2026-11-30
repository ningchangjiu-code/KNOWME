import fs from 'node:fs/promises';
import path from 'node:path';

const tag = process.argv[2];
const match = /^v(\d+\.\d+\.\d+)$/.exec(tag ?? '');

if (!match) {
  throw new Error('Release tags must use the vMAJOR.MINOR.PATCH format.');
}

const version = match[1];
const packageFiles = [
  'package.json',
  path.join(
    'packages',
    'frontend',
    'apps',
    'electron-renderer',
    'package.json'
  ),
  path.join('packages', 'frontend', 'apps', 'electron', 'package.json'),
];

for (const packageFile of packageFiles) {
  const packageJson = JSON.parse(await fs.readFile(packageFile, 'utf8'));
  packageJson.version = version;
  await fs.writeFile(
    packageFile,
    `${JSON.stringify(packageJson, null, 2)}\n`,
    'utf8'
  );
}

console.log(`Set KNOWME release version to ${version}.`);
