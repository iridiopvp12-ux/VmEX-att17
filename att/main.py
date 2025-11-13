import sys
import os
import FreeSimpleGUI as sg
from pathlib import Path
import json
import traceback
import shutil
import logging
from typing import Optional


APP_NAME = "MeuAppFiscal"


def get_app_data_path() -> Path:
    """
    Retorna o caminho para a pasta de dados do aplicativo em AppData\Roaming.
    Cria a pasta se ela não existir.
    """
    try:

        app_data_dir = Path(os.environ['APPDATA']) / APP_NAME
        app_data_dir.mkdir(parents=True, exist_ok=True)
        return app_data_dir
    except Exception as e:
        sg.popup_error(f"Erro Crítico: Não foi possível criar o diretório de dados em AppData.\n{e}", title="Erro de Permissão")
        sys.exit(1)

def get_resource_path(relative_path: str) -> Path:
    """
    Retorna o caminho para um recurso BUNDLED (read-only).
    Funciona em dev (.py) e no .exe --onefile.
    """
    try:
        if getattr(sys, 'frozen', False):
            base_path = Path(sys._MEIPASS)
        else:
            base_path = Path(__file__).resolve().parent

        return base_path / relative_path
    except Exception as e:
        sg.popup_error(f"Erro Crítico: Não foi possível localizar o caminho do recurso.\n{e}", title="Erro de Recurso")
        sys.exit(1)
# Fim get_resource_path

DATA_PATH = get_app_data_path()
db_usuarios_path = DATA_PATH / 'database_usuarios.json'
db_empresas_path = DATA_PATH / 'database.db'


config_path = get_resource_path('config.json')


if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))


try:
    from app.config import ConfigLoader
    from app.logging_config import setup_logging
    from app.app_controller import AppController
    from app import empresa_logic
except ImportError as e:
    sg.popup_error(f"Erro fatal: Não foi possível importar módulos essenciais.\n{e}", title="Erro de Importação")
    sys.exit(1)

config_obj = None
try:
    config_obj = ConfigLoader(
        config_path=config_path,
        db_usuarios_path=db_usuarios_path,
        icons_path=None,
        base_path=DATA_PATH,
        db_empresas_path=db_empresas_path
    )
    setup_logging(config_obj.log_directory_path, config_obj.log_level, "SYSTEM")
except Exception as e:
    logging.basicConfig(level=logging.ERROR)
    logging.critical(f"Falha crítica ao carregar ConfigLoader ou configurar logging: {e}\n{traceback.format_exc()}")
    sg.popup_error(f"Erro fatal ao carregar configuração: {e}", title="Erro de Configuração")
    sys.exit(1)

def _copy_master_file_if_not_exists(filename: str, destination_path: Path):
    """Copia um arquivo mestre da origem dos recursos para o destino se ele não existir."""
    if not destination_path.exists():
        logging.info(f"'{filename}' não encontrado em AppData. Copiando versão mestre...")
        try:
            master_path = get_resource_path(filename)
            shutil.copy2(master_path, destination_path)
            logging.info(f"Cópia do '{filename}' concluída.")
        except Exception as e:
            logging.critical(f"Erro fatal ao copiar '{filename}' mestre: {e}", exc_info=True)
            sg.popup_error(f"Erro fatal ao copiar '{filename}' mestre.\n{e}", title="Erro de Instalação")
            sys.exit(1)

def initialize_data_files():
    """
    Verifica se os arquivos de dados existem em AppData.
    Se não existirem, copia a "versão mestre" (de dentro do .exe) para lá.
    """
    _copy_master_file_if_not_exists('database_usuarios.json', db_usuarios_path)
    _copy_master_file_if_not_exists('database.db', db_empresas_path)

def main():
    """Função principal que inicializa e executa a aplicação."""
    try:
        logging.info("Aplicação 'MeuAppFiscal' iniciada.")
        initialize_data_files()

        config = config_obj
        empresa_logic.inicializar_banco(config.db_empresas_path)

        theme_def = config.theme_definition
        if theme_def and isinstance(theme_def, dict):
            sg.theme_add_new(config.theme_name, theme_def)
            sg.theme(config.theme_name)
        else:
            logging.warning(f"Definição do tema '{config.theme_name}' inválida ou ausente. Usando tema padrão.")

        controller = AppController(config)
        controller.run()

    except (FileNotFoundError, json.JSONDecodeError) as e:
        error_type = "Arquivo de Recurso Não Encontrado" if isinstance(e, FileNotFoundError) else "Erro de Configuração"
        logging.critical(f"Erro fatal: {error_type}.\n{e}", exc_info=True)
        sg.popup_error(f"Erro fatal: {error_type}.\n{e}\nVerifique a instalação e os arquivos de configuração.", title=error_type)
        sys.exit(1)
    except Exception as e:
        logging.critical(f"Erro inesperado na inicialização:\n{traceback.format_exc()}", exc_info=True)
        sg.popup_error(f"Erro inesperado na inicialização:\n{e}\n\n{traceback.format_exc()}", title="Erro Fatal")
        sys.exit(1)

if __name__ == "__main__":
    main()
