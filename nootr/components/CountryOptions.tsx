import { COUNTRY_MAIN, COUNTRY_REST } from "@/lib/countries";

/** Opções do seletor de país: os principais no topo e, abaixo, todos os países em
 * ordem alfabética. Usado dentro de um `<select>` (onboarding e Perfil). */
export function CountryOptions() {
  return (
    <>
      <optgroup label="Principais">
        {COUNTRY_MAIN.map((c) => (
          <option key={c.id} value={c.id}>
            {c.label}
          </option>
        ))}
      </optgroup>
      <optgroup label="Todos os países">
        {COUNTRY_REST.map((c) => (
          <option key={c.id} value={c.id}>
            {c.label}
          </option>
        ))}
      </optgroup>
    </>
  );
}
