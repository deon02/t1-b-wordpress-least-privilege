import http from 'k6/http';
import { check } from 'k6';
export const options = {
  vus: 4,
  duration: '30s',
  summaryTrendStats: ['avg', 'med', 'p(95)', 'min', 'max'],
  thresholds: { checks: ['rate==1'], http_req_failed: ['rate==0'] },
};
export default function () {
  const paths = ['/', '/?p=4', '/?s=Research', '/?rest_route=/wp/v2/posts&per_page=5'];
  const path=paths[__ITER % paths.length];
  const r=http.get('http://wordpress'+path, {headers: {Host:'localhost:8081'}, redirects:0});
  check(r, { 'HTTP 200': x=>x.status===200, 'nonempty body': x=>Boolean(x.body) && x.body.length>100 });
}
