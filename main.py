# -*- coding: utf-8 -*-

# --- Importações do Kivy ---
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.graphics import Color, Ellipse, Line
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.properties import ListProperty, NumericProperty
from kivy.animation import Animation
from kivy.core.audio import SoundLoader
from kivy.uix.gridlayout import GridLayout  # <-- Importação para o novo layout
from kivy.uix.image import Image  # <-- Importação para imagem

# --- Outras importações necessárias ---
import serial
import serial.tools.list_ports
import random
import pyautogui

# --- Configurações Iniciais ---
ITENS_PARA_SORTEAR = ['Revista 1', 'Revista 2', 'Liberado 3', 'Liberado 4', 'Liberado 5']
SOM_LIBERADO = 'liberado.mp3'
SOM_ACESSO_NEGADO = 'voz_feminina.mp3'

# --- Cores (formato Kivy: R, G, B, A normalizados de 0 a 1) ---
COR_FUNDO = (13 / 255, 26 / 255, 38 / 255, 1)
COR_LAMPADA_APAGADA = (0.5, 0.5, 0.5, 1)
COR_LAMPADA_LIBERADO = (0, 1, 0, 1)
COR_LAMPADA_NEGADO = (1, 0, 0, 1)
COR_TEXTO = (1, 1, 1, 1)

# Variável global para a conexão com o Arduino
arduino = None


def encontrar_arduino_porta():
    """Função para encontrar a porta serial do Arduino automaticamente."""
    ports = serial.tools.list_ports.comports()
    for port in ports:
        if "Arduino" in port.description or "CH340" in port.description or "USB-SERIAL" in port.description:
            print(f"Arduino encontrado na porta: {port.device}")
            return port.device
    print("Nenhum Arduino encontrado.")
    return None


def conectar_arduino():
    """Tenta estabelecer a conexão serial com o Arduino."""
    global arduino
    porta_arduino = encontrar_arduino_porta()
    if porta_arduino:
        try:
            arduino = serial.Serial(porta_arduino, 9600, timeout=1)
            print(f"Conectado ao Arduino na porta {porta_arduino}")
        except Exception as e:
            print(f"Não foi possível conectar ao Arduino. Erro: {e}")
            arduino = None
    else:
        print("O programa continuará sem a leitura do sensor.")


class LampadaWidget(Widget):
    """Widget customizado para desenhar um anel de luz moderno e animado."""
    cor = ListProperty(COR_LAMPADA_APAGADA)
    glow_scale = NumericProperty(1.0)  # Usado para animar o brilho

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Redesenha a lâmpada se a posição, tamanho ou cor mudar
        self.bind(pos=self.atualizar_canvas, size=self.atualizar_canvas, cor=self.atualizar_canvas)

    def atualizar_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            # 1. Efeito de brilho (um círculo maior e semitransparente)
            glow_size = min(self.width, self.height) * 0.8 * self.glow_scale
            Color(*self.cor[:3], 0.2)  # Mesma cor, mas com baixa opacidade
            Ellipse(pos=(self.center_x - glow_size / 2, self.center_y - glow_size / 2), size=(glow_size, glow_size))

            # 2. Círculo central sólido
            tamanho_centro = min(self.width, self.height) * 0.6
            Color(*self.cor)
            Ellipse(pos=(self.center_x - tamanho_centro / 2, self.center_y - tamanho_centro / 2),
                    size=(tamanho_centro, tamanho_centro))

            # 3. Anel externo para acabamento
            tamanho_anel = min(self.width, self.height) * 0.7
            Color(0.8, 0.8, 0.8, 0.5)  # Cinza claro para o anel
            Line(circle=(self.center_x, self.center_y, tamanho_anel / 2), width=2)

    def animar_ativacao(self):
        """Animação de 'pulso' quando o sorteio é ativado."""
        Animation.cancel_all(self, 'glow_scale')  # Cancela animações anteriores
        anim = Animation(glow_scale=1.5, duration=0.2, t='out_quad') + \
               Animation(glow_scale=1.0, duration=0.5, t='out_elastic')
        anim.start(self)


class SorteadorLayout(BoxLayout):
    """Layout principal da aplicação."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = 'vertical'
        self.padding = 10
        self.spacing = 10  # Espaçamento entre os widgets

        self.pode_sortear = True
        self.sensor_ativado_debounce = False

        self.lampada = LampadaWidget(size_hint=(1, 0.6))
        self.add_widget(self.lampada)

        self.label_instrucao = Label(
            text='Aproxime a mão do sensor', font_size='32sp',
            color=COR_TEXTO, size_hint=(1, 0.2)
        )
        self.add_widget(self.label_instrucao)

        self.label_resultado = Label(
            text='', font_size='40sp', bold=True,
            color=COR_TEXTO, size_hint=(1, 0.2)
        )
        self.add_widget(self.label_resultado)

        # --- Adicionando o rótulo com o nome do desenvolvedor ---
        self.label_desenvolvedor = Label(
            text='Desenvolvido por: Luis Carlos F Rodrigues', font_size='18sp',
            color=(0.7, 0.7, 0.7, 1), size_hint=(1, None), height=30
        )
        self.add_widget(self.label_desenvolvedor)
        # --------------------------------------------------------

        self._keyboard = Window.request_keyboard(self._on_keyboard_closed, self)
        self._keyboard.bind(on_key_down=self._on_key_down)

    def _on_keyboard_closed(self):
        self._keyboard.unbind(on_key_down=self._on_key_down)
        self._keyboard = None

    def _on_key_down(self, keyboard, keycode, text, modifiers):
        """Dispara o sorteio ao pressionar a tecla ENTER."""
        if keycode[1] == 'enter' and self.pode_sortear:
            print("Tecla ENTER pressionada. Simulando sorteio.")
            self.sortear()
        return True

    def verificar_sensor(self, dt):
        """Lê os dados da porta serial em intervalos regulares."""
        global arduino
        if arduino and arduino.in_waiting > 0:
            try:
                linha = arduino.readline().decode('utf-8', errors='ignore').strip()
                if not linha: return

                distancia = float(linha)

                if 0 < distancia < 15:
                    if self.pode_sortear and not self.sensor_ativado_debounce:
                        self.sensor_ativado_debounce = True
                        self.sortear()
                else:
                    self.sensor_ativado_debounce = False
            except (ValueError, UnicodeDecodeError):
                pass
            except Exception as e:
                print(f"Erro inesperado na leitura serial: {e}")
                self.sensor_ativado_debounce = False

    def sortear(self):
        """Executa a lógica principal do sorteio."""
        if not self.pode_sortear: return

        print("Iniciando sorteio.")
        self.pode_sortear = False
        item = random.choice(ITENS_PARA_SORTEAR)

        self.label_instrucao.text = "..."
        self.label_resultado.text = f"Sorteado: {item}"

        self.lampada.animar_ativacao()

        if item in ['Revista 1', 'Revista 2']:
            self.lampada.cor = COR_LAMPADA_NEGADO
            self.tocar_som(SOM_ACESSO_NEGADO)
        else:
            self.lampada.cor = COR_LAMPADA_LIBERADO
            self.tocar_som(SOM_LIBERADO)

        Clock.schedule_once(self.apagar_lampada, 3)
        Clock.schedule_once(self.liberar_sorteio, 5)

    def apagar_lampada(self, dt):
        self.lampada.cor = COR_LAMPADA_APAGADA

    def liberar_sorteio(self, dt):
        self.pode_sortear = True
        self.label_instrucao.text = "Aproxime a mão do sensor"
        self.label_resultado.text = ""
        print("Sorteio liberado!")

    def tocar_som(self, caminho_arquivo):
        """Carrega e toca um som usando o SoundLoader do Kivy."""
        sound = SoundLoader.load(caminho_arquivo)
        if sound:
            sound.play()
        else:
            print(f"Não foi possível carregar o som: {caminho_arquivo}")

    def manter_ativo(self, dt):
        """Move o mouse sutilmente para evitar que o PC entre em modo de espera."""
        pyautogui.move(1, 0, duration=0)
        pyautogui.move(-1, 0, duration=0)


class SorteadorApp(App):
    """Classe principal da aplicação Kivy."""

    def build(self):
        Window.clearcolor = COR_FUNDO
        Window.size = (800, 600)
        self.title = "Sorteador Kivy"
        self.layout = SorteadorLayout()
        return self.layout

    def on_start(self):
        """Método executado quando o aplicativo inicia."""
        conectar_arduino()
        Clock.schedule_interval(self.layout.verificar_sensor, 1.0 / 100.0)
        Clock.schedule_interval(self.layout.manter_ativo, 60)

    def on_stop(self):
        """Método executado quando o aplicativo fecha."""
        global arduino
        if arduino and arduino.is_open:
            arduino.close()
            print("Conexão com Arduino fechada.")


if __name__ == "__main__":
    SorteadorApp().run()
