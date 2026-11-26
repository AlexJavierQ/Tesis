import { useState } from "react";
import { GraduationCap, CircleAlert } from "lucide-react";
import { api, setToken } from "../api";

/**
 * Formulario de login.
 * Al enviar: llama a /login, guarda el token y avisa al padre con onOk(usuario).
 */
export default function Login({ onOk }) {
  const [usuario, setUsuario] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [enviando, setEnviando] = useState(false);

  async function enviar(e) {
    e.preventDefault();
    setError(null); setEnviando(true);
    try {
      const r = await api.login(usuario, password);
      setToken(r.token);
      onOk(r.usuario);
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="pantalla-login">
      <form className="caja-login" onSubmit={enviar}>
        <div className="login-marca">
          <div className="marca-logo"><GraduationCap size={30} /></div>
          <h1>Asistente de Prácticum</h1>
          <p className="subtitulo">Respuestas sobre tus prácticas, con la fuente a la vista.</p>
        </div>

        <label className="campo">
          <span>Usuario o correo</span>
          <input value={usuario} onChange={(e) => setUsuario(e.target.value)}
                 autoComplete="username" spellCheck={false} required autoFocus />
        </label>
        <label className="campo">
          <span>Contraseña</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                 autoComplete="current-password" required />
        </label>

        {error && <div className="error-formulario" role="alert"><CircleAlert size={16} />{error}</div>}

        <button type="submit" className="btn btn-primario" disabled={enviando}>
          {enviando ? "Entrando…" : "Iniciar sesión"}
        </button>
        <p className="login-pie">Universidad Técnica Particular de Loja</p>
      </form>
    </div>
  );
}
