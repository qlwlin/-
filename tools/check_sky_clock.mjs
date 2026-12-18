// node --test tools/check_sky_clock.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { TownClock } from "../web/game/sky.js";
const near = (actual, expected) => assert.ok(Math.abs(actual-expected)<1e-6, `${actual} ≈ ${expected}`);

for (const seconds of [80, 240]) {
  test(`day and night in ${seconds}s without a quest`, () => {
    const clock = new TownClock();
    const progress = {phase:"morning"};
    clock.sync(progress);
    const start = clock.last;
    const seen = new Set();
    for (let i=0; i<=seconds; i++) {
      clock.sync(progress);
      clock.advance(start+i*1000,seconds,false);
      seen.add(clock.period(false));
    }
    assert.deepEqual([...seen],["morning","afternoon","dusk","night"]);
    near(clock.hour,8.5);
    assert.equal(progress.phase,"morning");
  });
}

test("quest time takes priority until the show finishes", () => {
  const clock = new TownClock();
  clock.sync({phase:"morning"});
  clock.advance(clock.last+40000,80,false);
  assert.equal(clock.period(false),"night");
  for (const [phase,hour] of [["afternoon",14],["dusk",17.35],["night",21.75],["christmas",8]]) {
    clock.sync({phase});
    clock.advance(clock.last+4000,80,false);
    assert.equal(clock.period(false),phase);
    assert.equal(clock.hour,hour);
    clock.advance(clock.last+20000,80,false);
    near(clock.hour,phase==="afternoon" ? 20 : hour);
  }
  clock.advance(clock.last+20000,80,true);
  near(clock.hour,14);
});

test("changing speed and entering a building preserve elapsed time", () => {
  const clock = new TownClock();
  clock.sync({phase:"morning"});
  clock.advance(clock.last+10000,80,false);
  clock.sync({phase:"morning",scene:"bakery"});
  clock.advance(clock.last+10000,240,false);
  near(clock.hour,12.5);
  clock.sync({phase:"morning"},true);
  assert.equal(clock.hour,8.5);
});
