import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = (__ENV.TARGET_URL || 'http://127.0.0.1:30080').replace(/\/+$/, '');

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

export default function () {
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

  // 3. Authenticated HR admin read
  const listRes = http.get(`${BASE_URL}/api/employees`, {
    headers: {
      'X-Portal-Role': 'hr-admin',
      'X-Portal-Email': 'loadtest@innovatech.nl',
    },
  });
  check(listRes, {
    'admin list status 200': (r) => r.status === 200,
  });

  // 4. RBAC negative check (unauthenticated -> 403 expected, not counted as http_req_failed)
  const deniedRes = http.get(`${BASE_URL}/api/employees`, {
    responseCallback: http.expectedStatuses(403),
  });
  check(deniedRes, {
    'unauthorized returns 403': (r) => r.status === 403,
  });

  sleep(1);
}
