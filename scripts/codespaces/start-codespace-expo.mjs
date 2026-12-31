// Legacy host execution cannot enforce the reviewed container/source boundary.
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
export async function start() {
  throw new Error(
    'Legacy host Expo startup disabled. Use the legitimately delivered trusted controller after hosted acceptance.',
  );
}
if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  start().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
