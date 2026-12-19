// A steaming enamel bowl on a gingham tablecloth, woven from small tiles. Tiles at rest are painted once
// and reused, so each frame only draws the ones that are up.
const COLS = 96, ROWS = 46, GAP = 0.13, TILT = 0.72, STEPS = 40;
const canvas = document.getElementById('bowl');
const brush = canvas.getContext('2d');
const still = document.createElement('canvas');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const height = new Float32Array(COLS * ROWS), speed = new Float32Array(COLS * ROWS);
let view, shape, pointer = null, started = 0, last = 0, frame = 0, visible = true;

const mix = (from, to, amount) => `rgb(${from.map((value, i) => Math.round(value + (to[i] - value) * amount)).join(' ')})`;
const shades = (from, to) => Array.from({ length: STEPS + 1 }, (_, i) => mix(from, to, i / STEPS));

// Gingham has three reds: where no stripe runs, where one does, and where two cross.
const CHECK = 4;
const CLOTH = [[206, 100, 86], [178, 56, 48], [142, 27, 25]];
const ENAMEL = { top: [255, 255, 255], side: [176, 190, 222] }, RIM = { top: [52, 92, 205], side: [23, 48, 111] };
const paints = [ENAMEL, RIM].map(({ top, side }) => CLOTH.map((red) => (
  { tops: shades(red, top), sides: shades(red.map((value) => value * 0.55), side) })));
const striped = (index) => Math.floor(index / CHECK) % 2;

// The bowl as a small picture: one pixel per tile.
function drawShape(centre, middle) {
  const small = document.createElement('canvas');
  small.width = COLS; small.height = ROWS;
  const g = small.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#fff';
  g.translate(centre, middle);
  g.beginPath(); g.arc(0, 0, 13, 0, Math.PI); g.fill();
  g.fillRect(-16, -1, 32, 3);
  g.fillRect(-6, 12, 12, 2);
  const { data } = g.getImageData(0, 0, COLS, ROWS);
  return { centre, middle, level: Float32Array.from({ length: COLS * ROWS }, (_, i) => data[i * 4 + 3] / 255) };
}

function steam(col, row, time) {
  const rise = shape.middle - 3 - row;
  if (rise < 0 || rise > 14) return 0;
  let most = 0;
  for (const [strand, offset] of [-8, 0, 8].entries()) {
    const x = shape.centre + offset + 1.7 * Math.sin(rise * 0.5 - time * 1.1 + strand * 1.9);
    const near = Math.max(0, 1 - Math.abs(col + 0.5 - x) / 1.35);
    most = Math.max(most, near * (0.65 + 0.35 * Math.sin(rise * 0.8 - time * 2.2 + strand)));
  }
  return most * (1 - rise / 16);
}

function project(x, y, z) {
  const scale = view.zoom / (view.distance + y * Math.sin(TILT) - z * Math.cos(TILT));
  return [view.x + x * scale, view.y - (y * Math.cos(TILT) + z * Math.sin(TILT)) * scale];
}

function quad(g, colour, ...corners) {
  g.fillStyle = g.strokeStyle = colour;
  g.beginPath();
  for (const [x, y] of corners) g.lineTo(x, y);
  g.closePath(); g.fill(); g.stroke();  // the stroke's round joins soften the corners
}

function tile(g, col, row, up, light) {
  const left = col - COLS / 2 + GAP, right = left + 1 - 2 * GAP;
  const back = ROWS / 2 - row - GAP, front = back - 1 + 2 * GAP, top = 0.35 + up;
  const step = Math.round(Math.min(1, Math.max(0, light)) * STEPS);
  const nearLeft = project(left, front, top), nearRight = project(right, front, top);
  const onRim = Math.abs(row - shape.middle) < 2 && shape.level[row * COLS + col] > 0;
  const { tops, sides } = paints[onRim ? 1 : 0][striped(col) + striped(row)];
  quad(g, sides[step], nearLeft, nearRight, project(right, front, 0), project(left, front, 0));
  quad(g, tops[step], project(left, back, top), project(right, back, top), nearRight, nearLeft);
}

function resize() {
  const box = canvas.getBoundingClientRect(), ratio = Math.min(devicePixelRatio, 2);
  visible = box.width > 0 && box.height > 0;
  if (!visible) return;
  canvas.width = still.width = box.width * ratio;
  canvas.height = still.height = box.height * ratio;
  const narrow = box.width < 900;
  const unit = narrow ? Math.min(box.width / 37, 17) : Math.max(box.width / 88, Math.min(box.width / 66, box.height / 33));  // one tile, in pixels
  view = { distance: 60, zoom: unit * 60 * ratio, x: canvas.width / 2, y: canvas.height * (narrow ? 0.71 : 0.5) };
  const shift = narrow ? 0 : Math.min(box.width / unit / 2 - 21, 22);
  shape = drawShape(Math.round(COLS / 2 + shift), narrow ? 22 : 24);
  const g = still.getContext('2d');
  for (const each of [g, brush]) { each.lineWidth = unit * 0.16 * ratio; each.lineJoin = 'round'; }
  for (let row = 0; row < ROWS; row++) for (let col = 0; col < COLS; col++) tile(g, col, row, 0, 0);
}

function draw(now) {
  const time = now / 1000, dt = Math.min(0.033, time - last || 0.016), age = time - started;
  last = time;
  brush.clearRect(0, 0, canvas.width, canvas.height);
  brush.drawImage(still, 0, 0);
  for (let row = 0; row < ROWS; row++) {
    // The bowl fills from its foot upwards, then the steam starts.
    const arrived = calm.matches || age > 0.25 + (shape.middle + 14 - row) * 0.035;
    for (let col = 0; col < COLS; col++) {
      const i = row * COLS + col, solid = shape.level[i];
      let goal = arrived ? solid : 0;
      if (!solid && (calm.matches || age > 1.1)) goal = steam(col, row, calm.matches ? 2 : time);
      if (calm.matches) height[i] = goal;
      else {
        const lift = pointer ? 0.9 * Math.exp(-((col - pointer[0]) ** 2 + (row - pointer[1]) ** 2) / 7) : 0;
        speed[i] += ((goal + lift - height[i]) * 130 - speed[i] * 15) * dt;
        height[i] += speed[i] * dt;
      }
      if (height[i] > 0.015) tile(brush, col, row, height[i] * 1.5, height[i]);
    }
  }
  frame = visible && !calm.matches ? requestAnimationFrame(draw) : 0;
}

function play() {
  if (!frame) frame = requestAnimationFrame(draw);
}

const hero = canvas.parentElement;
hero.addEventListener('pointermove', (event) => {
  if (event.pointerType === 'touch') return;
  const box = canvas.getBoundingClientRect(), ratio = canvas.width / box.width;
  const right = ((event.clientX - box.left) * ratio - view.x) / view.zoom;
  const down = ((event.clientY - box.top) * ratio - view.y) / view.zoom;
  const y = (-down * view.distance) / (Math.cos(TILT) + down * Math.sin(TILT));
  pointer = [right * (view.distance + y * Math.sin(TILT)) + COLS / 2 - 0.5, ROWS / 2 - y - 0.5];
});
hero.addEventListener('pointerleave', () => { pointer = null; });
new ResizeObserver(() => { resize(); if (visible) play(); }).observe(canvas);
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  if (visible) play();
}).observe(canvas);
calm.addEventListener('change', play);
resize();
started = performance.now() / 1000;
play();
