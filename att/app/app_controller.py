# att/app/app_controller.py

import sys
import FreeSimpleGUI as sg
from pathlib import Path
import json
from typing import List, Optional, Any, Dict, Callable
import traceback
import logging
from datetime import datetime

# --- Bloco de Segurança de Importação ---
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

try:
    from app.logging_config import setup_logging
    from app.config import ConfigLoader
    from app.auth import AuthManager
    from app.ui.login_window import LoginWindow
    from app.ui.menu_window import MenuWindow
    from app.ui.analyzer_window import AnalyzerWindow
    from app.ui.admin_menu_window import AdminMenuWindow
    from app.ui import sped_filter_window
except ImportError as e:
    sg.popup_error(f"Erro crítico de importação no Controlador:\n{e}\n\nVerifique as dependências e a estrutura de pastas.", title="Erro de Importação")
    traceback.print_exc()
    sys.exit(1)


class AppController:
    """
    Classe principal que gerencia o ciclo de vida e o fluxo da aplicação.
    """
    def __init__(self, config: ConfigLoader) -> None:
        self.config: ConfigLoader = config
        self.logged_in_user: str | None = None
        self.user_permissions: List[str] = []
        self.tool_map: Dict[str, Dict[str, Any]] = {}

        try:
            self.authenticator: AuthManager = AuthManager(
                self.config.db_usuarios_path,
                self.config.admin_user
            )
        except Exception as e:
            sg.popup_error(f"Erro ao inicializar o AuthManager:\n{e}", title="Erro de Autenticação")
            traceback.print_exc()
            sys.exit(1)

    def _setup_tool_map(self):
        """Configura o mapeamento de chaves de ferramentas para suas classes e permissões."""
        if not self.logged_in_user:
            return

        self.tool_map = {
            '-ANALISADOR-': {
                'window': AnalyzerWindow,
                'permissions': ['run_analysis'],
                'args': [self.config, self.logged_in_user, self.user_permissions]
            },
            '-FILTRO_SPED-': {
                'window': sped_filter_window.SpedFilterWindow,
                'permissions': ['run_filtro_sped'],
                'args': [self.config, self.logged_in_user]
            },
            '-ADMIN_MENU-': {
                'window': AdminMenuWindow,
                'permissions': ['manage_users', 'view_logs'],
                'check_mode': 'any',
                'args': [self.config, self.logged_in_user]
            }
        }

    def _has_permission(self, required_permissions: List[str], check_mode: str = 'all') -> bool:
        """Verifica se o usuário tem as permissões necessárias."""
        if not required_permissions:
            return True
        if check_mode == 'any':
            return any(p in self.user_permissions for p in required_permissions)
        return all(p in self.user_permissions for p in required_permissions)

    def run(self) -> None:
        """Inicia o loop principal da aplicação (Login -> Menu)."""
        if not self.config or not self.authenticator:
            logging.error("Falha na inicialização do controller (config ou auth). Encerrando.")
            sg.popup_error("Falha na inicialização do controller (config ou auth). Encerrando.")
            return
        try:
            while True:
                login_win = LoginWindow(self.config, self.authenticator)
                username, permissions = login_win.run()

                if not username:
                    break  # Usuário fechou a janela de login

                self.logged_in_user = username
                self.user_permissions = permissions
                self._setup_tool_map()

                setup_logging(self.config.log_directory_path, self.config.log_level, username)
                logging.info(f"Usuário '{username}' logado com permissões: {permissions}")

                menu_win = MenuWindow(self.config, self.logged_in_user, self.user_permissions)
                wants_to_logout = menu_win.run(self)

                logging.info(f"Usuário '{username}' fazendo logout.")
                setup_logging(self.config.log_directory_path, self.config.log_level, "SYSTEM")

                if not wants_to_logout:
                    break  # Usuário fechou o menu principal

            logging.info("Aplicação encerrada.")
        except Exception as e:
            logging.critical(f"Erro inesperado no loop principal do AppController:\n{traceback.format_exc()}", exc_info=True)
            sg.popup_error(f"Erro inesperado na aplicação:\n{e}", title="Erro Fatal")

    def _launch_tool(self, tool_key: str) -> None:
        """
        Inicia a janela da ferramenta com base no mapeamento de ferramentas.
        Verifica as permissões antes de abrir a janela.
        """
        logging.info(f"Tentando iniciar ferramenta: {tool_key}")

        if not self.logged_in_user or not self.config:
            sg.popup_error("Erro de autenticação ou configuração.", title="Erro")
            logging.error("Usuário não logado ou config ausente ao tentar iniciar ferramenta.")
            return

        tool_config = self.tool_map.get(tool_key)

        if not tool_config:
            if tool_key != '-ADMIN_EMPRESAS-':  # Tratado no menu_window
                logging.warning(f"Ferramenta '{tool_key}' não reconhecida pelo AppController.")
                sg.popup_no_wait(f"Ferramenta '{tool_key}' não reconhecida ou em desenvolvimento.", title="Aviso")
            return

        required_permissions = tool_config.get('permissions', [])
        check_mode = tool_config.get('check_mode', 'all')

        if self._has_permission(required_permissions, check_mode):
            try:
                window_class = tool_config['window']
                args = tool_config.get('args', [])
                logging.info(f"Abrindo {window_class.__name__}...")

                instance = window_class(*args)
                instance.run()
                logging.info(f"{window_class.__name__} fechada.")
            except Exception as e:
                logging.critical(f"Erro CRÍTICO ao iniciar ou rodar a ferramenta {tool_key}:\n{traceback.format_exc()}", exc_info=True)
                sg.popup_error(f"Ocorreu um erro CRÍTICO ao tentar abrir a ferramenta '{tool_key}':\n\n{e}", title="Erro da Ferramenta")
        else:
            logging.warning(f"Usuário '{self.logged_in_user}' sem permissão para '{tool_key}'.")
            sg.popup_notify("Você não tem permissão para acessar esta ferramenta.", title="Acesso Negado")
