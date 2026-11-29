import test from 'node:test';
import assert from 'node:assert/strict';
import {Conversation,intended,mistaken} from './flow.js';
test('only the reviewed replacement reaches the one-chat outbox',()=>{
  const c = new Conversation();
  assert.equal(c.confirm(),false);
  c.record(); c.stop(); c.review(mistaken);
  assert.equal(c.reply,'');
  c.record();
  assert.equal(c.confirm(),false);
  c.stop(); c.review(intended.normalize('NFD'));
  assert.equal(c.confirm(),true);
  assert.equal(c.reply,intended);
  assert.equal(c.confirm(),false);
  assert.equal(c.record(),false);
});
test('silence cannot create a sendable draft',()=>{
  const c = new Conversation(); c.record(); c.stop();
  assert.equal(c.review('  '),false);
  assert.equal(c.confirm(),false);
});
