import net from 'net';

/**
 * Resolve a free TCP port, starting at `start`.
 * Binds 0.0.0.0 so a port held on any local interface is treated as taken.
 * Does not kill the process that owns a busy port.
 */
export function checkPortFree(port, host = '0.0.0.0') {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.unref();
    const finish = (free) => {
      server.removeAllListeners();
      if (server.listening) {
        server.close(() => resolve(free));
      } else {
        resolve(free);
      }
    };
    server.once('error', () => finish(false));
    server.listen({ port, host, exclusive: true }, () => finish(true));
  });
}

export async function findFreePort(start, { host = '0.0.0.0', attempts = 30 } = {}) {
  const first = Number(start);
  if (!Number.isInteger(first) || first < 1 || first > 65535) {
    throw new Error(`Invalid port ${start}. Use an integer from 1 to 65535.`);
  }
  for (let offset = 0; offset < attempts; offset += 1) {
    const port = first + offset;
    if (port > 65535) break;
    if (await checkPortFree(port, host)) {
      return port;
    }
  }
  throw new Error(
    `No free TCP port between ${first} and ${Math.min(65535, first + attempts - 1)}. ` +
    `Stop the program using those ports, or set FRONTEND_PORT and BACKEND_PORT to a free pair.`
  );
}

/**
 * Pick a frontend/backend pair that does not collide.
 * PORT is intentionally ignored: many hosts set it for a single process,
 * and treating it as the API port made the UI proxy miss the backend.
 */
export async function chooseDevPorts(env = process.env) {
  const preferredFront = parseInt(env.FRONTEND_PORT || env.VITE_PORT || '27888', 10);
  const preferredBack = parseInt(env.BACKEND_PORT || '27889', 10);
  const backendPort = await findFreePort(preferredBack);
  let frontStart = preferredFront;
  if (frontStart === backendPort) frontStart += 1;
  let frontendPort = await findFreePort(frontStart);
  if (frontendPort === backendPort) {
    frontendPort = await findFreePort(backendPort + 1);
  }
  return {
    frontendPort,
    backendPort,
    frontendMoved: frontendPort !== preferredFront,
    backendMoved: backendPort !== preferredBack,
    preferredFront,
    preferredBack,
  };
}
