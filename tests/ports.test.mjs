import { createServer } from 'net';
import test from 'node:test';
import assert from 'node:assert/strict';
import { chooseDevPorts, findFreePort } from '../scripts/ports.js';

function hold(port) {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once('error', reject);
    server.listen({ port, host: '0.0.0.0', exclusive: true }, () => resolve(server));
  });
}

test('findFreePort skips a port that is already taken', async () => {
  const start = await findFreePort(27950);
  const busy = await hold(start);
  try {
    const next = await findFreePort(start);
    assert.notEqual(next, start);
    assert.ok(next > start);
  } finally {
    await new Promise((resolve) => busy.close(resolve));
  }
});

test('chooseDevPorts never assigns the UI and the API the same port', async () => {
  const ports = await chooseDevPorts({ FRONTEND_PORT: '28111', BACKEND_PORT: '28111' });
  assert.notEqual(ports.frontendPort, ports.backendPort);
  assert.equal(ports.backendPort, 28111);
  assert.equal(ports.frontendPort, 28112);
});

test('chooseDevPorts ignores PORT so a host port cannot steal the API', async () => {
  const ports = await chooseDevPorts({ PORT: '8000' });
  assert.equal(ports.preferredBack, 27889);
  assert.notEqual(ports.backendPort, 8000);
});
