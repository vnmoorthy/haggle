// Gentle snow over every page. Switched off for people who prefer less motion.
export function snow(amount = 70) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = Object.assign(document.createElement("canvas"), { id: "snow", ariaHidden: "true" }), x = c.getContext("2d");
  document.body.prepend(c);
  let flakes = [];
  const size = () => {
    c.width = innerWidth; c.height = innerHeight;
    flakes = Array.from({ length: Math.min(amount, innerWidth / 12) }, () => ({ x: Math.random() * c.width, y: Math.random() * c.height, r: 0.8 + Math.random() * 2.2, v: 0.3 + Math.random() * 0.8 }));
  };
  const fall = () => {
    x.clearRect(0, 0, c.width, c.height); x.fillStyle = "#ffffff99";
    for (const f of flakes) { f.y = f.y > c.height ? -4 : f.y + f.v; x.beginPath(); x.arc(f.x + Math.sin(f.y / 50) * 9, f.y, f.r, 0, 7); x.fill(); }
    requestAnimationFrame(fall);
  };
  addEventListener("resize", size); size(); fall();
}
