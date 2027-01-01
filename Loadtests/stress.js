import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = (__ENV.TARGET_URL || 'http://127.0.0.1:30080').replace(/\/+$/, '');
const ADMIN_EMAIL = __ENV.PORTAL_ADMIN_EMAIL || 'hr@innovatech.nl';
const ADMIN_PASSWORD = __ENV.PORTAL_ADMIN_PASSWORD || '';

export const options = {
  stages: [
    { duration: '30s', target: 50 },
    { duration: '30s', target: 100 },
    { duration: '30s', target: 200 },
    { duration: '30s', target: 300 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.50'],
  },
};

export function setup() {
  if (!ADMIN_PASSWORD) {
    throw new Error('PORTAL_ADMIN_PASSWORD env var is required for authenticated k6 stress test.');
  }
  const res = http.post(
    `${BASE_URL}/api/auth/login`,
    JSON.stringify({ email: ADMIN_EMAIL, password: ADMIN_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } }
  );
  return { token: res.json('token') };
}

export default function (data) {
  const healthRes = http.get(`${BASE_URL}/health`);
  check(healthRes, {
    'health 200': (r) => r.status === 200,
  });

  const listRes = http.get(`${BASE_URL}/api/employees`, {
    headers: {
      Authorization: `Bearer ${data.token}`,
    },
  });
  check(listRes, {
    'employees 200': (r) => r.status === 200,
  });

  sleep(0.5);
}
