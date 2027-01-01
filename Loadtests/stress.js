import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = (__ENV.TARGET_URL || 'http://127.0.0.1:30080').replace(/\/+$/, '');

export const options = {
  stages: [
    { duration: '30s', target: 50 },
    { duration: '30s', target: 100 },
    { duration: '30s', target: 200 },
    { duration: '30s', target: 300 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    // Stress test records breaking point rather than failing CI on high load;
    // keep a sanity bound so complete target outage is still flagged.
    http_req_failed: ['rate<0.50'],
  },
};

export default function () {
  const healthRes = http.get(`${BASE_URL}/health`);
  check(healthRes, {
    'health 200': (r) => r.status === 200,
  });

  const listRes = http.get(`${BASE_URL}/api/employees`, {
    headers: {
      'X-Portal-Role': 'hr-admin',
      'X-Portal-Email': 'stress@innovatech.nl',
    },
  });
  check(listRes, {
    'employees 200': (r) => r.status === 200,
  });

  sleep(0.5);
}
