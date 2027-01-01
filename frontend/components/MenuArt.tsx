/** Un dibujo por página para el menú: dice de un vistazo qué se ve adentro. `d` se traza al pasar por encima. */
const wave = (y: number, a: number) => `M0 ${y} C20 ${y - a} 34 ${y + a} 60 ${y} S100 ${y - a} 120 ${y}`;
const GRADES = ["#6C7092", "#6C7092", "#927A8E", "#DBA088", "#FFF0E2"];
const CELLS = [0, 1, 1, 2, 1, 0, 1, 2, 3, 3, 2, 1, 1, 3, 4, 4, 3, 2, 0, 2, 3, 4, 2, 1];
const DOTS = [[18, 48], [28, 38], [36, 52], [46, 44], [30, 56], [58, 54], [70, 24], [80, 34], [88, 18], [96, 30], [74, 14], [104, 20]] as const;

const ART: Record<string, React.ReactNode> = {
  "/en-un-minuto": <><circle className="soft" cx="60" cy="36" r="25" /><path className="d" d="M60 11 A25 25 0 1 1 38.3 23.5" /><path className="hot" d="M60 36 V19 M60 36 L70 42" /><path className="soft" d="M54 5 H66" /></>,
  "/recorrido": <><path className="d" d="M0 30 C18 26 26 12 44 14 S70 30 86 22 S110 14 120 18" /><path className="soft" d="M30 19 L22 58 M44 14 L46 62 M52 16 L66 56 M88 21 L92 52" /><path className="hot" d="M25 44 L22 58 M45.3 40 L46 56 M60 38 L64 50" /></>,
  "/rocas": <><path d={`${wave(20, 9)} V68 H0Z`} fill="#3D8FE8" /><path d={`${wave(34, -8)} V68 H0Z`} fill="#1FA884" /><path d={`${wave(47, 8)} V68 H0Z`} fill="#D070B8" /><path d="M46 68 C44 44 52 30 60 20 C70 32 76 46 74 68Z" fill="#E0553F" /></>,
  "/variografia": <g transform="rotate(-20 60 34)"><ellipse className="d" cx="60" cy="34" rx="46" ry="20" /><ellipse className="soft" cx="60" cy="34" rx="30" ry="13" /><ellipse className="soft" cx="60" cy="34" rx="14" ry="6" /><path className="hot" d="M14 34 H106" /></g>,
  "/estimacion": <>{CELLS.map((g, i) => <rect key={i} x={13 + (i % 6) * 16} y={3 + Math.floor(i / 6) * 16} width="14.6" height="14.6" fill={GRADES[g]} />)}</>,
  "/recursos": <><path d="M12 10 C30 34 52 46 110 54 V60 H12Z" fill="#6C7092" opacity=".55" /><path className="d" d="M12 10 C30 34 52 46 110 54" /><path className="soft" d="M12 6 V60 H112" /><path className="hot" d="M40 6 V60" /></>,
  "/rajo": <><path className="d" d="M0 10 H18 L22 20 H30 L34 30 H42 L46 40 H52 L55 52 H67 L70 40 H76 L80 30 H88 L92 20 H100 L104 10 H120" /><path className="soft" d="M26 14 H96 M38 26 H84 M49 38 H73" strokeDasharray="3 4" /><path className="hot" d="M55 58 H67" /></>,
  "/economia": <><path className="soft" d="M6 38 H114" />{[-10, -20, -24, 12, 22, 30, 24, 18].map((h, i) => <rect key={i} x={12 + i * 12.6} y={h > 0 ? 38 - h : 38} width="8.6" height={Math.abs(h)} fill={h > 0 ? "#DBA088" : "#7C7FA6"} />)}</>,
  "/precio-del-oro": <><path className="soft" d="M6 36 H114" strokeDasharray="4 4" /><path className="d" d="M6 56 L18 52 L28 54 L38 46 L48 48 L58 44 L68 46 L78 36 L88 30 L96 12 L104 20 L114 16" /><circle cx="114" cy="16" r="3.4" fill="#FFF0E2" /></>,
  "/machine-learning": <><path className="d" d="M10 14 C40 18 52 34 60 62" />{DOTS.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="3.6" fill={i < 6 ? "#7C7FA6" : "#DBA088"} />)}</>,
  "/planta": <><path className="soft" d="M22 18 V56 H98 V18 M60 8 V46 M50 46 H70" /><path className="d" d="M22 26 C32 22 40 30 50 26 S70 22 80 26 S92 28 98 26" />{[[36, 46], [44, 36], [76, 48], [84, 38], [30, 36], [90, 48]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="2.6" className="hot" />)}</>,
  "/molienda": <><circle className="d" cx="60" cy="34" r="27" /><path className="soft" d="M33 34 H14 M87 34 H106 M37 48 C48 40 64 50 82 30" />{[[46, 50], [55, 53], [64, 52], [72, 46], [59, 45], [78, 38]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="3.4" className="hot" />)}</>,
  "/como-esta-hecho": <><path className="d" d="M20 34 H46 M46 34 C58 34 56 16 70 16 H98 M46 34 C58 34 56 52 70 52 H98" />{[[20, 34], [46, 34], [98, 16], [98, 52]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="6.5" fill={i < 2 ? "#7C7FA6" : "#DBA088"} />)}</>,
};
export default function MenuArt({ of }: { of: string }) { return <svg className="art" viewBox="0 0 120 68" preserveAspectRatio="xMidYMid slice" aria-hidden>{ART[of]}</svg>; }
