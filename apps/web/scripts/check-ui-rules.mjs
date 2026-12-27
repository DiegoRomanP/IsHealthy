import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const EMOJI_REGEX = /\p{Extended_Pictographic}/u;
const BLOCKING_DIALOG_REGEX = /\bwindow\.(confirm|alert|prompt)\s*\(/;
const CSS_VAR_DEF_REGEX = /(--[a-z0-9-]+)\s*:/gi;
const CSS_VAR_USE_REGEX = /var\(\s*(--[a-z0-9-]+)\s*[,)]/gi;
const KEYFRAMES_REGEX = /@keyframes\s+([a-z0-9_-]+)/gi;
const HEX_COLOR_REGEX = /#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})\b/i;
const ACCENT_BAR_REGEX = /\bborder-(?:left|right)\s*:\s*([3-9]|\d{2,})px\s+solid\b/i;
const BARE_1FR_REGEX = /grid-template-columns\s*:[^;]*\b1fr\b/i;

function walk(dir, results = []) {
  if (!fs.existsSync(dir)) return results;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === '__tests__' || entry.name === 'node_modules' || entry.name === 'dist') continue;
      walk(full, results);
    } else {
      results.push(full);
    }
  }
  return results;
}

function stripStringsAndComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

function lineOf(text, index) {
  let line = 1;
  for (let i = 0; i < index; i += 1) {
    if (text.charCodeAt(i) === 10) line += 1;
  }
  return line;
}

export function runUiRules(webRoot) {
  const srcDir = path.join(webRoot, 'src');
  const stylesDir = path.join(srcDir, 'styles');
  const violations = [];

  const rel = (file) => path.relative(webRoot, file).replace(/\\/g, '/');

  const tsFiles = walk(srcDir).filter((file) => /\.(ts|tsx)$/.test(file));
  for (const file of tsFiles) {
    const content = fs.readFileSync(file, 'utf8');
    const lines = content.split('\n');
    const base = path.basename(file);

    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i];
      if (EMOJI_REGEX.test(line)) {
        violations.push({ rule: 'no-ui-emojis', file: rel(file), line: i + 1, message: 'UI emoji detected' });
      }
      if (BLOCKING_DIALOG_REGEX.test(line)) {
        violations.push({
          rule: 'no-blocking-dialogs',
          file: rel(file),
          line: i + 1,
          message: 'Use ConfirmDialog instead of window.confirm/alert/prompt',
        });
      }
      if (
        ['FeedPage.tsx', 'ProductsPage.tsx', 'ProductDetailPage.tsx', 'PostDetailPage.tsx', 'AnalyzePage.tsx'].includes(base) &&
        /\bPageSpinner\b/.test(line)
      ) {
        violations.push({
          rule: 'no-page-spinner-in-feature-views',
          file: rel(file),
          line: i + 1,
          message: 'Use structural Skeleton primitives instead of PageSpinner',
        });
      }
    }
  }

  const globalCssPath = path.join(stylesDir, 'global.css');
  const definedVars = new Set();
  if (fs.existsSync(globalCssPath)) {
    const globalCss = stripStringsAndComments(fs.readFileSync(globalCssPath, 'utf8'));
    let match;
    while ((match = CSS_VAR_DEF_REGEX.exec(globalCss)) !== null) {
      definedVars.add(match[1]);
    }
  }

  const cssFiles = walk(stylesDir).filter((file) => file.endsWith('.css'));
  const seenKeyframes = new Map();

  for (const file of cssFiles) {
    const raw = fs.readFileSync(file, 'utf8');
    const cleaned = stripStringsAndComments(raw);
    const base = path.basename(file);

    let varMatch;
    CSS_VAR_USE_REGEX.lastIndex = 0;
    while ((varMatch = CSS_VAR_USE_REGEX.exec(cleaned)) !== null) {
      const name = varMatch[1];
      if (!definedVars.has(name)) {
        violations.push({
          rule: 'no-undefined-css-vars',
          file: rel(file),
          line: lineOf(cleaned, varMatch.index),
          message: `Undefined CSS custom property ${name}`,
        });
      }
    }

    let kfMatch;
    KEYFRAMES_REGEX.lastIndex = 0;
    while ((kfMatch = KEYFRAMES_REGEX.exec(cleaned)) !== null) {
      const name = kfMatch[1];
      const prev = seenKeyframes.get(name);
      if (prev) {
        violations.push({
          rule: 'no-duplicate-keyframes',
          file: rel(file),
          line: lineOf(cleaned, kfMatch.index),
          message: `Duplicate @keyframes ${name} (already declared in ${prev})`,
        });
      } else {
        seenKeyframes.set(name, rel(file));
      }
    }

    if (base === 'social.css' || base === 'analyze-products.css') {
      const lines = raw.split('\n');
      for (let i = 0; i < lines.length; i += 1) {
        if (HEX_COLOR_REGEX.test(lines[i])) {
          violations.push({
            rule: 'no-hardcoded-hex-in-feature-css',
            file: rel(file),
            line: i + 1,
            message: 'Use :root --color-* token instead of hardcoded hex color',
          });
        }
        if (ACCENT_BAR_REGEX.test(lines[i])) {
          violations.push({
            rule: 'no-one-sided-accent-bar',
            file: rel(file),
            line: i + 1,
            message: 'Avoid thick one-sided decorative accent borders',
          });
        }
      }
    }

    const feedGridBlockRegex = /\.feed-grid\s*\{[^}]*\}/g;
    let blockMatch;
    while ((blockMatch = feedGridBlockRegex.exec(cleaned)) !== null) {
      const block = blockMatch[0];
      if (BARE_1FR_REGEX.test(block) && !block.includes('minmax(0, 1fr)')) {
        violations.push({
          rule: 'no-bare-1fr-feed-grid',
          file: rel(file),
          line: lineOf(cleaned, blockMatch.index),
          message: '.feed-grid must use minmax(0, 1fr) instead of bare 1fr',
        });
      }
    }
  }

  const motionCssPath = path.join(stylesDir, 'motion.css');
  if (seenKeyframes.size > 0 && fs.existsSync(motionCssPath)) {
    const motionCss = fs.readFileSync(motionCssPath, 'utf8');
    if (!/@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)/.test(motionCss)) {
      violations.push({
        rule: 'require-reduced-motion',
        file: rel(motionCssPath),
        line: 1,
        message: 'motion.css must declare @media (prefers-reduced-motion: reduce)',
      });
    }
  }

  return violations;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
  const violations = runUiRules(webRoot);
  if (violations.length > 0) {
    for (const v of violations) {
      console.error(`[${v.rule}] ${v.file}:${v.line} — ${v.message}`);
    }
    console.error(`\nUI rules check failed with ${violations.length} violation(s).`);
    process.exit(1);
  }
  console.log('UI rules check passed (0 violations).');
}
