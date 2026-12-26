/** El cerro y su gemelo: arriba el perfil del terreno, abajo el mismo perfil vuelto rajo, banco a banco. */
export default function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg className="logo" width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <path d="M2.5 15 L11 4.5 L16 10.2 L20 6.6 L29.5 15" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinejoin="round" strokeLinecap="round" />
      <path d="M2.5 18.6 H29.5 M7 22.4 H25 M11.2 26.2 H20.8" stroke="var(--logo-pit, currentColor)" strokeWidth="2.3" strokeLinecap="round" />
    </svg>
  );
}
