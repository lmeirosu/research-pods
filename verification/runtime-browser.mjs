import {readFile, mkdir} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';

const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || '../dashboard/node_modules/playwright/index.mjs');
const info = JSON.parse(await readFile(resolve(process.env.VERIFICATION_POD, '.pod/dashboard.json'), 'utf8'));
const output = resolve(process.env.VERIFICATION_OUTPUT);
await mkdir(output, {recursive:true});
const browser = await chromium.launch({headless:true, ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {})});
try {
 const page = await browser.newPage({viewport:{width:1200, height:1000}});
 const errors = [];
 page.on('pageerror', error => errors.push(error.message));
 await page.goto(`http://127.0.0.1:${info.port}/#token=${info.token}`);
 await page.getByRole('heading', {name:'release-verification-fixture', exact:true}).waitFor();
 assert.equal(new URL(page.url()).hash, '');
 await page.getByRole('navigation', {name:'Runs in this pod'}).getByRole('button', {name:/success/i}).click();
 await page.locator('.hub-tile').filter({hasText:'Outputs'}).click();
 await page.getByRole('button', {name:/success.json/}).click();
 await page.getByLabel('Output preview').getByText('{"result":42}', {exact:true}).waitFor();
 await page.getByRole('navigation', {name:'Runs in this pod'}).getByRole('button', {name:/failure/i}).click();
 assert.equal(await page.getByRole('button', {name:/success.json/}).count(), 0);
 await page.getByRole('button', {name:/failure.txt/}).click();
 await page.getByLabel('Output preview').getByText('preserved failure', {exact:true}).waitFor();
 await page.locator('[data-agent="fixture"]').click();
 await page.getByLabel('Agent activity history').waitFor();
 await page.screenshot({path:resolve(output, 'runtime-browser.png'), fullPage:true});
 assert.deepEqual(errors, []);
} finally {
 await browser.close();
}
