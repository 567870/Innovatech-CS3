import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = (__ENV.TARGET_URL || 'http://127.0.0.1:30080').replace(/\/+$/, '');
const ADMIN_EMAIL = __ENV.PORTAL_ADMIN_EMAIL || 'hr@innovatech.nl';
const ADMIN_PASSWORD = __ENV.PORTAL_ADMIN_PASSWORD || '';

export const options = {
  stages: [
    { duration: '20s', target: 25 },
    { duration: '40s', target: 50 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

export function setup() {
  if (!ADMIN_PASSWORD) {
    throw new Error('PORTAL_ADMIN_PASSWORD env var is required for authenticated k6 baseline.');
  }
  const res = http.post(
    `${BASE_URL}/api/auth/login`,
    JSON.stringify({ email: ADMIN_EMAIL, password: ADMIN_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } }
  );
  check(res, { 'setup login 200': (r) => r.status === 200 });
  return { token: res.json('token') };
}

export default function (data) {
  // 1. Static frontend check
  const uiRes = http.get(`${BASE_URL}/`);
  check(uiRes, {
    'UI status 200': (r) => r.status === 200,
  });

  // 2. Health check (verifies Nginx -> Flask API -> RDS MySQL)
  const healthRes = http.get(`${BASE_URL}/health`);
  check(healthRes, {
    'health status 200': (r) => r.status === 200,
    'database connected': (r) => r.json('database') === 'connected',
  });

  // 3. Authenticated HR admin read using signed Bearer token
  const listRes = http.get(`${BASE_URL}/api/employees`, {
    headers: {
      Authorization: `Bearer ${data.token}`,
    },
  });
  check(listRes, {
    'admin list status 200': (r) => r.status === 200,
  });

  // 4. Negative auth check (missing/spoofed header without token -> 401 expected)
  const deniedRes = http.get(`${BASE_URL}/api/employees`, {
    headers: { 'X-Portal-Role': 'hr-admin' },
    responseCallback: http.expectedStatuses(401),
  });
  check(deniedRes, {
    'unauthenticated returns 401': (r) => r.status === 401,
  });

  sleep(1);
}
