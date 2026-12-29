/** Límite de solicitudes por visitante: deja pasar ráfagas cortas y frena el uso sostenido. */
export class Limiter {
  private readonly seen = new Map<string, { left: number; at: number }>();
  private readonly burst: number;
  private readonly perSecond: number;
  private readonly maxVisitors: number;

  /** `burst`: solicitudes seguidas; `perSecond`: cuántas se recuperan por segundo; `maxVisitors`: cuántos se recuerdan. */
  constructor(burst: number, perSecond: number, maxVisitors = 5000) {
    this.burst = burst;
    this.perSecond = perSecond;
    this.maxVisitors = maxVisitors;
  }

  /** Cuenta una solicitud. Devuelve 0 si pasa o, si no, los segundos que hay que esperar. */
  take(visitor: string, now = Date.now()): number {
    const known = this.seen.get(visitor);
    const left = known ? Math.min(this.burst, known.left + (Math.max(0, now - known.at) / 1000) * this.perSecond) : this.burst;
    const passes = left >= 1;
    // Se vuelve a poner al final: el primero del mapa es quien lleva más tiempo sin pedir.
    this.seen.delete(visitor);
    this.seen.set(visitor, { left: passes ? left - 1 : left, at: now });
    if (this.seen.size > this.maxVisitors) this.seen.delete(this.seen.keys().next().value!);
    return passes ? 0 : Math.ceil((1 - left) / this.perSecond);
  }
}
