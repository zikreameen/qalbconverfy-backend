// k6 run -e BASE=https://staging.qalbconverfy.zeaipc.in loadtest/discovery.js
//
// Public discovery surface: feed explore, hashtag page, search.
// Auth-only endpoints (following feed) need a session cookie; see README.
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE || 'http://localhost:8000';
const TAGS = ['sukoon', 'ishq', 'mehfil', 'dil'];

export const options = {
  scenarios: {
    explore: {
      executor: 'constant-arrival-rate',
      rate: 150,
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 100,
      maxVUs: 300,
      exec: 'explore',
    },
    hashtags: {
      executor: 'constant-arrival-rate',
      rate: 100,
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 80,
      maxVUs: 250,
      exec: 'hashtags',
    },
    search: {
      executor: 'constant-arrival-rate',
      rate: 50,
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 60,
      maxVUs: 200,
      exec: 'search',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.001'],
    'http_req_duration{scenario:explore}': ['p(95)<60'],
    'http_req_duration{scenario:hashtags}': ['p(95)<80'],
    'http_req_duration{scenario:search}': ['p(95)<120'],
  },
};

export function explore() {
  const res = http.get(`${BASE}/api/v1/feed/explore?limit=20`, { tags: { scenario: 'explore' } });
  check(res, {
    'explore 200': (r) => r.status === 200,
    'explore has results': (r) => Array.isArray(r.json('results')),
  });
  sleep(0.1);
}

export function hashtags() {
  const tag = TAGS[Math.floor(Math.random() * TAGS.length)];
  const res = http.get(`${BASE}/api/v1/hashtags/${tag}/content`, {
    tags: { scenario: 'hashtags' },
  });
  check(res, { 'hashtag 200': (r) => r.status === 200 });
  sleep(0.1);
}

export function search() {
  const res = http.get(`${BASE}/api/v1/search?q=sukoon&type=all`, {
    tags: { scenario: 'search' },
  });
  check(res, {
    'search 200': (r) => r.status === 200,
    'search has content key': (r) => Object.hasOwn(r.json(), 'content'),
  });
  sleep(0.1);
}
