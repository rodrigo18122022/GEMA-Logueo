"""Provision the Logueo roles and first protected admin on local SQL Server."""
from getpass import getpass

import bcrypt
import pyodbc


CONNECTION = (
    "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
    "DATABASE=db_ad0a4f_gema;Trusted_Connection=yes;TrustServerCertificate=yes;"
)


def get_admin_details():
    username = (input("Usuario [ADMIN_LOGUEO]: ").strip() or "ADMIN_LOGUEO").upper()
    email = input("Correo: ").strip().lower()
    if len(username) > 50 or not email or len(email) > 200:
        raise ValueError("Revisa el usuario y el correo.")
    password = getpass("Contraseña: ")
    if password != getpass("Repite la contraseña: "):
        raise ValueError("Las contraseñas no coinciden.")
    password_bytes = password.encode("utf-8")
    if len(password.strip()) < 4 or len(password_bytes) > 72:
        raise ValueError("Usa al menos cuatro caracteres y un máximo de 72 bytes.")
    return username, email, bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")


def provision():
    connection = pyodbc.connect(CONNECTION, timeout=5)
    try:
        cursor = connection.cursor()
        cursor.execute("SET XACT_ABORT ON; SET NOCOUNT ON;")
        schema_ready = cursor.execute(
            """SELECT CASE WHEN COL_LENGTH('auth.Usuarios', 'SistemaID') IS NOT NULL
                AND COL_LENGTH('auth.Usuarios', 'VersionSeguridad') IS NOT NULL
                AND COL_LENGTH('auth.Roles', 'EsProtegido') IS NOT NULL
                THEN 1 ELSE 0 END"""
        ).fetchone()[0]
        if not schema_ready:
            raise ValueError("Aplica primero la migración de autenticación validada en Mapeo.")

        # Serialize provisioning on the local database.
        cursor.execute("""
            IF @@TRANCOUNT = 0 BEGIN TRANSACTION;
            DECLARE @result int;
            EXEC @result = sys.sp_getapplock
                @Resource = 'gema:logueo:provision', @LockMode = 'Exclusive',
                @LockOwner = 'Transaction', @LockTimeout = 5000;
            SELECT @result;
        """)
        if cursor.fetchone()[0] < 0:
            raise ValueError("Hay otro aprovisionamiento de Logueo en curso.")
        system = cursor.execute(
            "SELECT SistemaID FROM auth.Sistemas WHERE Codigo = N'logueo' AND Estado = 'A'"
        ).fetchone()
        if not system:
            raise ValueError("El sistema Logueo no está registrado y activo.")
        system_id = system[0]

        roles = {}
        for name, description, protected in (
            ("admin", "Administrador de Logueo.", True),
            ("logueador", "Acceso total a Logueo y gestión de usuarios y roles.", True),
            ("lectura", "Rol disponible para la futura matriz de permisos.", False),
        ):
            row = cursor.execute(
                "SELECT RolID, Estado FROM auth.Roles WHERE SistemaID = ? AND Nombre = ?",
                system_id, name,
            ).fetchone()
            if row is None:
                row = cursor.execute(
                    """INSERT auth.Roles (SistemaID, Nombre, Descripcion, Estado, EsProtegido)
                       OUTPUT INSERTED.RolID, INSERTED.Estado VALUES (?, ?, ?, 'A', ?)""",
                    system_id, name, description, protected,
                ).fetchone()
            if row[1] != "A":
                raise ValueError(f"El rol {name} ya existe y está inactivo. Revísalo antes de continuar.")
            if protected:
                cursor.execute("UPDATE auth.Roles SET EsProtegido = 1 WHERE RolID = ?", row[0])
            roles[name] = row[0]

        existing = cursor.execute(
            """SELECT Usuario, Estado, RolID FROM auth.Usuarios
               WHERE SistemaID = ? AND EsProtegido = 1""", system_id,
        ).fetchone()
        if existing:
            if existing[1] != "A" or existing[2] != roles["admin"]:
                raise ValueError("Revisa el estado o rol de la cuenta protegida existente.")
            connection.commit()
            print(f"Logueo ya tiene administrador protegido: {existing[0]}.")
            return

        username, email, password_hash = get_admin_details()
        if cursor.execute("SELECT 1 FROM auth.Usuarios WHERE Usuario = ?", username).fetchone():
            raise ValueError("Ese nombre de usuario ya existe en GEMA.")
        if cursor.execute(
            "SELECT 1 FROM auth.Usuarios WHERE SistemaID = ? AND Email = ?", system_id, email
        ).fetchone():
            raise ValueError("Ese correo ya existe dentro de Logueo.")
        cursor.execute(
            """INSERT auth.Usuarios
               (SistemaID, Usuario, Email, ContrasenaHash, NombreCompleto, RolID,
                Estado, EsProtegido, UsuarioRegistro)
               VALUES (?, ?, ?, ?, N'Administrador de Logueo', ?, 'A', 1, ?)""",
            system_id, username, email, password_hash, roles["admin"], username,
        )
        connection.commit()
        print(f"Administrador de Logueo creado: {username}.")
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        provision()
    except (ValueError, pyodbc.Error) as exc:
        raise SystemExit(f"No se completó el aprovisionamiento: {exc}") from None
