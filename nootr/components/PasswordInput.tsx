"use client";

import { useId, useState, type InputHTMLAttributes } from "react";
import { Icon } from "@/components/Icon";
import { PASSWORD_RULES } from "@/lib/password";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "className" | "id" | "value"> & {
  label: string;
  value: string;
  /** Para senha NOVA: mostra o que ainda falta, cada item some quando é atendido. */
  checklist?: boolean;
};

/** Campo de senha com o botão de olho, para a pessoa conferir o que digitou. */
export function PasswordInput({ label, checklist = false, ...props }: Props) {
  const id = useId();
  const rulesId = `${id}-regras`;
  const [visible, setVisible] = useState(false);
  const missing = checklist ? PASSWORD_RULES.filter((rule) => !rule.test(props.value)) : [];

  return (
    <div>
      <label htmlFor={id} className="label-caps">
        {label}
      </label>
      <div className="relative">
        <input
          {...props}
          id={id}
          type={visible ? "text" : "password"}
          aria-describedby={checklist ? rulesId : undefined}
          // Visível, o campo vira texto comum: o teclado não pode corrigir a senha.
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          // O Edge desenha um olho próprio, que ficaria em dobro com o nosso.
          className="input-field pr-12 [&::-ms-reveal]:hidden"
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? "Ocultar senha" : "Mostrar senha"}
          className="absolute inset-y-0 right-0 flex w-12 items-center justify-center rounded-r-md text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
        >
          <Icon name={visible ? "eyeOff" : "eye"} size={20} />
        </button>
      </div>
      {checklist && (
        <ul id={rulesId} aria-live="polite" aria-label="O que falta na senha">
          {missing.map((rule) => (
            <li key={rule.label} className="mt-2 flex items-center gap-2 text-xs font-medium text-red-500">
              <Icon name="close" size={14} strokeWidth={2.5} />
              {rule.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
