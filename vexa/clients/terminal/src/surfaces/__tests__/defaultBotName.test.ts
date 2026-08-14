import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { defaultBotName } from '../defaultBotName';

describe('defaultBotName', () => {
  beforeEach(() => {
    delete process.env.NEXT_PUBLIC_DEFAULT_BOT_NAME;
  });

  afterEach(() => {
    delete process.env.NEXT_PUBLIC_DEFAULT_BOT_NAME;
  });

  it('returns "Enterprise Brain" when env is unset', () => {
    expect(defaultBotName()).toBe('Enterprise Brain');
  });

  it('reads env at call time', () => {
    expect(defaultBotName()).toBe('Enterprise Brain');
    process.env.NEXT_PUBLIC_DEFAULT_BOT_NAME = 'MyBot';
    expect(defaultBotName()).toBe('MyBot');
    delete process.env.NEXT_PUBLIC_DEFAULT_BOT_NAME;
    expect(defaultBotName()).toBe('Enterprise Brain');
  });

  it('trims whitespace', () => {
    process.env.NEXT_PUBLIC_DEFAULT_BOT_NAME = '  Assistant  ';
    expect(defaultBotName()).toBe('Assistant');
  });
});
