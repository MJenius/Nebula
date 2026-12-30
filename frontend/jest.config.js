const nextJest = require('next/jest')

const createJestConfig = nextJest({
  // Provide the path to your Next.js app to load next.config.js and .env files in your test environment
  dir: './',
})

// Add any custom config to be passed to Jest
const customJestConfig = {
  setupFilesAfterEnv: ['<rootDir>/jest.setup.js'],
  testEnvironment: 'jest-environment-jsdom',
  moduleNameMapper: {
    '^\\.\\./components/(AuthBootstrap|AuthModal|ErrorBoundary|ProfileSearch|QueryProvider|StarRating)\\.js$': '<rootDir>/components/$1.tsx',
    '^\\.\\./store/useAppStore\\.js$': '<rootDir>/store/useAppStore.ts',
    '^\\.\\./lib/api/hooks\\.js$': '<rootDir>/lib/api/hooks.ts',
    '^@/(.*)$': '<rootDir>/$1',
    '^react-force-graph-2d$': '<rootDir>/__mocks__/react-force-graph-2d.js',
  },
  modulePathIgnorePatterns: ['<rootDir>/.next/', '<rootDir>/node_modules/', '<rootDir>/e2e/'],
  testPathIgnorePatterns: ['<rootDir>/e2e/'],
  collectCoverageFrom: [
    'components/**/*.{js,tsx}',
    'lib/**/*.{js,ts}',
    '!lib/**/*.typecheck.ts',
    'store/**/*.{js,ts}',
    '!**/__mocks__/**',
  ],
  coverageThreshold: {
    global: { statements: 3.9, branches: 6, functions: 2, lines: 4 },
    './lib/api/': { statements: 70, branches: 60, functions: 65, lines: 70 },
    './store/': { statements: 45, branches: 20, functions: 20, lines: 45 },
  },
}

module.exports = createJestConfig(customJestConfig)
