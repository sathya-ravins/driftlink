// Redirect latency under a steady request rate.
//
//   k6 run -e API_URL=http://127.0.0.1:8787 loadtest/redirect.js
//
// setup() creates LINKS short links; the scenario then requests them at RATE
// redirects per second for DURATION, without following the 302, so only the
// shortener's own latency is measured.
import http from "k6/http";
import { check } from "k6";

const API_URL = (__ENV.API_URL || "http://127.0.0.1:8787").replace(/\/$/, "");
const LINKS = Number(__ENV.LINKS || 50);
const RATE = Number(__ENV.RATE || 50);
const DURATION = __ENV.DURATION || "60s";

export const options = {
  scenarios: {
    redirects: {
      executor: "constant-arrival-rate",
      rate: RATE,
      timeUnit: "1s",
      duration: DURATION,
      preAllocatedVUs: 20,
      maxVUs: 100,
    },
  },
  thresholds: {
    "http_req_duration{name:redirect}": ["p(95)<200"],
    "checks{name:redirect}": ["rate>0.999"],
  },
  summaryTrendStats: ["min", "med", "avg", "p(90)", "p(95)", "p(99)", "max"],
};

export function setup() {
  const codes = [];
  for (let i = 0; i < LINKS; i++) {
    const response = http.post(
      `${API_URL}/links`,
      JSON.stringify({ url: `https://example.org/load/${i}` }),
      { headers: { "content-type": "application/json" }, tags: { name: "create" } },
    );
    check(response, { "link created": (r) => r.status === 201 });
    codes.push(response.json("code"));
  }
  return { codes };
}

export default function ({ codes }) {
  const code = codes[Math.floor(Math.random() * codes.length)];
  const response = http.get(`${API_URL}/${code}`, { redirects: 0, tags: { name: "redirect" } });
  check(response, { "302 to destination": (r) => r.status === 302 }, { name: "redirect" });
}
