"""
PAX Wallet - Android Frontend (Kivy)
Usa lo stesso backend di wallet_backend.py
"""

import sys
import os
from pathlib import Path

# Aggiungi il percorso del progetto
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.recycleview import RecycleView
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.recycleview.layout import LayoutSelectionBehavior
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.metrics import dp
from kivy.properties import (StringProperty, ObjectProperty, ListProperty,
                             BooleanProperty)
from kivy.clock import Clock
from kivy.core.window import Window

from wallet_backend import (WalletBackend, create_backend,
                           format_time_ago, VERSION)


class SelectableRecycleBoxLayout(FocusBehavior, LayoutSelectionBehavior, RecycleBoxLayout):
    """Layout selezionabile: replica le proprieta' della vecchia regola kv."""

    default_size = (None, dp(44))
    default_size_hint = (1, None)
    size_hint_y = None
    orientation = 'vertical'
    spacing = dp(2)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(minimum_height=self.setter('height'))


class SelectableLabel(Label):
    """Viewclass delle liste selezionabili."""

    is_selected = BooleanProperty(False)


def make_scroll_list(size_hint_y):
    """Crea una lista a righe: (ScrollView, BoxLayout) pronta da popolare."""
    box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(2))
    box.bind(minimum_height=box.setter('height'))
    scroll = ScrollView(size_hint_y=size_hint_y)
    scroll.add_widget(box)
    return scroll, box


def make_list_row(text, height=dp(52), on_press=None):
    """Riga di lista: Label (sola lettura) oppure Button (toccabile)."""
    cls = Button if on_press else Label
    row = cls(text=text, size_hint_y=None, height=height,
              halign='left', valign='middle')
    row.bind(size=lambda inst, val: setattr(inst, 'text_size', (val[0] - dp(8), None)))
    if on_press:
        row.bind(on_release=on_press)
    return row


def make_scrollable_label(text, font_size='11sp', size_hint_y=1.0):
    """Testo di sola lettura, scorrevole e con a capo, SENZA selezione.

    E' una Label dentro una ScrollView: le Label non hanno i "manici" di
    selezione Android che invece restano visibili sui TextInput readonly.
    """
    from kivy.uix.label import Label
    from kivy.uix.scrollview import ScrollView
    _lbl = Label(text=str(text), font_size=font_size, size_hint_y=None,
                 halign='left', valign='top', markup=False)
    _lbl.bind(width=lambda inst, val: setattr(inst, 'text_size', (max(0, int(val)), None)))
    _lbl.bind(texture_size=lambda inst, val: setattr(inst, 'height', val[1]))
    _scroll = ScrollView(size_hint=(1, size_hint_y))
    _scroll.add_widget(_lbl)
    return _scroll


def copy_to_clipboard(text):
    """Copia ``text`` negli appunti (Android via pyjnius, fallback Kivy)."""
    value = "" if text is None else str(text)
    try:
        from jnius import autoclass, cast
        from android import mActivity
        Context = autoclass('android.content.Context')
        ClipData = autoclass('android.content.ClipData')
        JString = autoclass('java.lang.String')
        raw = mActivity.getSystemService(Context.CLIPBOARD_SERVICE)
        service = cast('android.content.ClipboardManager', raw)
        label = cast('java.lang.CharSequence', JString('paxwallet'))
        clip = cast('java.lang.CharSequence', JString(value))
        service.setPrimaryClip(ClipData.newPlainText(label, clip))
        return True
    except Exception as exc:
        print(f"[clipboard] android: {exc}")
    try:
        from kivy.core.clipboard import Clipboard
        Clipboard.copy(value)
        return True
    except Exception as exc:
        print(f"[clipboard] fallback: {exc}")
        return False


def copy_button(text, height='44dp', label=None):
    """Button "Copia": copia ``text`` (stringa o callable) e lampeggia "✓ Copiato"."""
    base = label or I18N.t("copy", "Copy")
    flashed = "✓ " + I18N.t("copied", "Copied")
    kwargs = {"text": base, "font_size": '12sp'}
    if height is not None:
        kwargs["size_hint_y"] = None
        kwargs["height"] = height
    btn = Button(**kwargs)

    def _do(*_a):
        value = text() if callable(text) else text
        ok = copy_to_clipboard(value)
        btn.text = flashed if ok else I18N.t("error", "Error")
        Clock.schedule_once(lambda _dt: setattr(btn, 'text', base), 1.5)

    btn.bind(on_press=_do)
    return btn


def make_selectable_list(size_hint_y, data=None):
    """Crea una RecycleView con layout selezionabile.

    In Python i figli vanno aggiunti esplicitamente (in kv lo faceva
    ``RecycleBoxLayout:`` dentro la regola della RecycleView).
    """
    rv = RecycleView(
        size_hint_y=size_hint_y,
        viewclass=SelectableLabel,
        data=data or [],
    )
    layout_manager = SelectableRecycleBoxLayout()
    rv.add_widget(layout_manager)
    rv.layout_manager = layout_manager

    # L'originale si appoggiava a una regola kv che esponeva ``selected_index``:
    # qui lo replichiamo agganciandolo alla selezione del layout.
    rv.selected_index = None

    def _on_selection(_inst, nodes):
        try:
            rv.selected_index = rv.data.index(nodes[0]) if nodes else None
        except (ValueError, IndexError):
            rv.selected_index = None

    layout_manager.bind(selected_nodes=_on_selection)
    return rv


_GUI_TRANSLATIONS = None


def _load_gui_translations():
    """Carica ``translations/gui/*.json`` senza dipendere dal package ``ui``.

    ``ui/__init__.py`` importa PySide6 (solo desktop): su Android va evitato.
    """
    global _GUI_TRANSLATIONS
    if _GUI_TRANSLATIONS is not None:
        return _GUI_TRANSLATIONS
    import json

    data = {}
    try:
        gui_dir = Path(__file__).resolve().parent / 'translations' / 'gui'
        if gui_dir.is_dir():
            for path in sorted(gui_dir.glob('*.json')):
                try:
                    data[path.stem] = json.loads(path.read_text(encoding='utf-8'))
                except Exception as exc:
                    print(f"[i18n] {path.name}: {exc}")
    except Exception as exc:
        print(f"[i18n] caricamento: {exc}")
    _GUI_TRANSLATIONS = data
    return data


class I18N:
    """Traduzioni EN/IT/ES/RU lette da translations/gui/*.json."""

    language = 'en'

    @classmethod
    def set_language(cls, lang):
        cls.language = lang or 'en'

    @classmethod
    def t(cls, key, default=None):
        data = _load_gui_translations()
        table = data.get(cls.language) or data.get('en') or {}
        value = table.get(key)
        if not value:
            return default if default is not None else key
        return value

    @classmethod
    def short(cls, key, default=None):
        """Traduzione compatta (senza il prefisso decorativo)."""
        text = cls.t(key, default)
        if not text:
            return text
        return text.replace('\u25c8', '').strip()

    @classmethod
    def available(cls):
        data = _load_gui_translations()
        order = ['en', 'it', 'es', 'ru']
        keys = [k for k in order if k in data]
        keys += [k for k in data if k not in order]
        return keys or ['en']


def load_prefs():
    """Preferenze UI (lingua, tema) in files/ui_prefs.json."""
    try:
        import json
        from paths import data_file
        path = data_file('ui_prefs.json', migrate=False)
        if path.exists():
            return json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        print(f"[ui] load_prefs: {exc}")
    return {}


def save_prefs(prefs):
    """Salva le preferenze UI."""
    try:
        import json
        from paths import data_file
        path = data_file('ui_prefs.json', migrate=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(prefs, indent=2), encoding='utf-8')
    except Exception as exc:
        print(f"[ui] save_prefs: {exc}")


RNS_CONFIG_TEMPLATE = """[reticulum]
  enable_transport = No
  share_instance = Yes
  shared_instance_port = 37428
  instance_control_port = 37429
  panic_on_interface_error = No

[logging]
  loglevel = 4

[filter]
  required_only = yes
  allowed_types = rns.rec.gateway, rns.rec.wallet

[interfaces]
  [[Default Interface]]
    type = AutoInterface
    interface_enabled = True
{tcp_block}"""


DEFAULT_RNS_GATEWAY = "93.44.160.196:4242"


def rns_config_path():
    """Percorso della config Reticulum dell'app (``files/.reticulum/config``)."""
    from paths import data_dir

    return data_dir() / '.reticulum' / 'config'


def _gateway_block(host, port):
    return ("  [[PAX Gateway]]\n"
            "    type = BackboneClientInterface\n"
            "    interface_enabled = True\n"
            f"    target_host = {host}\n"
            f"    target_port = {int(port)}\n")


def _upsert_gateway_block(text, host, port):
    """Aggiorna/aggiunge SOLO il blocco ``[[PAX Gateway]]``, senza toccare il resto.

    Le interfacce personalizzate (RNode BLE, TCP server, UDP, ...) restano
    intatte: e' la base per poter modificare liberamente la config RNS.
    """
    block_lines = _gateway_block(host, port).rstrip('\n').split('\n')
    lines = text.splitlines()

    # 1) blocco gia' presente: sostituisci solo le sue righe
    for idx, line in enumerate(lines):
        if line.strip() == '[[PAX Gateway]]':
            end = idx + 1
            while end < len(lines) and (lines[end].startswith('    ')
                                        or lines[end].strip() == ''):
                end += 1
            lines[idx:end] = block_lines
            return '\n'.join(lines) + '\n'

    # 2) sezione [interfaces] presente: inserisci subito dopo l'header
    for idx, line in enumerate(lines):
        if line.strip() == '[interfaces]':
            lines[idx + 1:idx + 1] = block_lines
            return '\n'.join(lines) + '\n'

    # 3) nessuna sezione interfaces: creala in coda
    if lines and lines[-1].strip():
        lines.append('')
    lines.append('[interfaces]')
    lines.extend(block_lines)
    return '\n'.join(lines) + '\n'


RNS_FILTER_BLOCK = ("[filter]\n"
                    "  required_only = yes\n"
                    "  allowed_types = rns.rec.gateway, rns.rec.wallet\n")


def _ensure_filter_section(text):
    """Aggiunge la sezione ``[filter]`` se assente (non tocca una esistente).

    Con ``required_only = yes`` RNS accetta in ingresso SOLO gli annunci degli
    aspect listati: il flood LXMF/nomadnet/I2P viene scartato prima del
    rate-limiter, cosi' gli annunci rns.rec.gateway/rns.rec.wallet non vengono
    piu' affamati (era la causa dei "nessun annuncio ricevuto").
    """
    lines = text.splitlines()
    if any(line.strip() == '[filter]' for line in lines):
        return text
    block = RNS_FILTER_BLOCK.rstrip('\n').split('\n')
    for idx, line in enumerate(lines):
        if line.strip() == '[interfaces]':
            lines[idx:idx] = block + ['']
            return '\n'.join(lines) + '\n'
    if lines and lines[-1].strip():
        lines.append('')
    lines.extend(block)
    return '\n'.join(lines) + '\n'


def ensure_rns_config(host=None, port=4242):
    """Crea la config RNS se assente; se esiste la PRESERVA (merge).

    Android non riceve multicast in modo affidabile (manca
    CHANGE_WIFI_MULTICAST_STATE), quindi di default si usa un
    BackboneClientInterface verso il gateway. La config non viene mai sovrascritta:
    se il file esiste viene aggiornato solo il blocco ``[[PAX Gateway]]``,
    cosi' le interfacce aggiunte a mano (RNode BLE, TCP server, ...) restano.
    """
    config_file = rns_config_path()
    try:
        config_file.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[rns] config dir: {exc}")
        return None

    if not config_file.exists():
        if host is None:
            host, _, port = DEFAULT_RNS_GATEWAY.partition(':')
            port = int(port or 4242)
        config_file.write_text(
            RNS_CONFIG_TEMPLATE.format(tcp_block='\n' + _gateway_block(host, port)),
            encoding='utf-8')
        print(f"[rns] config RNS creata con gateway TCP {host}:{port}")
        return config_file

    try:
        text = config_file.read_text(encoding='utf-8')
    except OSError as exc:
        print(f"[rns] lettura config: {exc}")
        return config_file

    new_text = text
    if host:
        new_text = _upsert_gateway_block(new_text, host, port)
    new_text = _ensure_filter_section(new_text)
    if new_text != text:
        try:
            config_file.write_text(new_text, encoding='utf-8')
            print("[rns] config RNS aggiornata (gateway/filter)")
        except OSError as exc:
            print(f"[rns] scrittura config: {exc}")
    return config_file


def confirm_dialog(title, message, on_confirm, confirm_text=None):
    if confirm_text is None:
        confirm_text = I18N.t("confirm")
    """Popup di conferma: chiama ``on_confirm()`` solo se l'utente accetta."""
    from kivy.uix.popup import Popup

    content = BoxLayout(orientation='vertical', spacing=8, padding=8)
    content.add_widget(Label(text=message, font_size='12sp'))
    btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
    btn_yes = Button(text=confirm_text)
    btn_no = Button(text=I18N.short('cancel', 'Annulla'))
    btn_box.add_widget(btn_yes)
    btn_box.add_widget(btn_no)
    content.add_widget(btn_box)

    popup = Popup(title=str(title), content=content, size_hint=(0.9, 0.38))
    btn_no.bind(on_press=popup.dismiss)

    def do_confirm(*_a):
        popup.dismiss()
        try:
            on_confirm()
        except Exception as exc:
            print(f"[ui] conferma: {exc}")

    btn_yes.bind(on_press=do_confirm)
    popup.open()


def _qr_bytes(b):
    """Normalizza un buffer camera in ``bytes`` (o None)."""
    if b is None:
        return None
    if isinstance(b, (bytes, bytearray)):
        return bytes(b)
    ts = getattr(b, 'tostring', None)
    if callable(ts):
        try:
            return ts()
        except Exception:
            pass
    try:
        return bytes(b)
    except Exception:
        return None


def _qr_display_rotation():
    """Gradi (0/90/180/270) per raddrizzare la camera posteriore su Android."""
    deg = 90
    try:
        from jnius import autoclass
        from android import mActivity
        Camera = autoclass('android.hardware.Camera')
        CameraInfo = autoclass('android.hardware.Camera$CameraInfo')
        info = CameraInfo()
        Camera.getCameraInfo(0, info)
        orient = int(info.orientation)
        try:
            disp = mActivity.getWindowManager().getDefaultDisplay()
            rot = int(disp.getRotation()) * 90
        except Exception:
            rot = 0
        deg = (orient - rot + 360) % 360
    except Exception as exc:
        print(f"[qr] orientamento default 90 ({exc})")
        deg = 90
    return deg


def _qr_frame_L(cam):
    """Estrae un frame in scala di grigi ('L') dalla camera; None se non pronto."""
    from PIL import Image as PILImage
    raw = getattr(cam, '_camera', None)
    if raw is None:
        return None
    # 1) Piano di luminanza NV21 (buffer preview callback): il piu affidabile
    try:
        gf = getattr(raw, 'grab_frame', None)
        res = getattr(raw, '_resolution', None)
        if callable(gf) and res:
            data = _qr_bytes(gf())
            w, h = int(res[0]), int(res[1])
            if data and w > 0 and h > 0 and len(data) >= w * h:
                return PILImage.frombytes('L', (w, h), data[:w * h])
    except Exception as exc:
        print(f"[qr] NV21 errore: {exc}")
    # 2) Fallback: readback dell'FBO (RGBA, origine in basso)
    try:
        fbo = getattr(raw, '_fbo', None)
        if fbo is not None:
            fw, fh = int(fbo.size[0]), int(fbo.size[1])
            px = _qr_bytes(getattr(fbo, 'pixels', None))
            if px and fw > 0 and fh > 0 and len(px) >= fw * fh * 4:
                im = PILImage.frombytes('RGBA', (fw, fh), px).convert('L')
                return im.transpose(PILImage.FLIP_TOP_BOTTOM)
    except Exception as exc:
        print(f"[qr] FBO errore: {exc}")
    return None


def _qr_decode(img):
    """Decodifica un QR provando le 4 rotazioni. Ritorna testo o None."""
    from PIL import Image as PILImage
    from pyzbar.pyzbar import decode
    for op in (None, PILImage.ROTATE_90, PILImage.ROTATE_180, PILImage.ROTATE_270):
        im = img if op is None else img.transpose(op)
        try:
            res = decode(im)
        except Exception:
            res = []
        if res:
            return res[0].data.decode('utf-8', 'ignore').strip()
    return None


def open_qr_scanner(on_result, title=None):
    """Popup con anteprima camera + decodifica QR (Android)."""
    if title is None:
        title = I18N.t("scan_qr")
    # permesso CAMERA a runtime (Android 6+)
    try:
        from android.permissions import request_permissions, Permission
        request_permissions([Permission.CAMERA])
    except Exception as exc:
        print(f"[qr] richiesta permesso camera non disponibile: {exc}")

    try:
        from kivy.uix.camera import Camera
        from kivy.uix.image import Image as KvImage
        from kivy.graphics.texture import Texture
    except Exception as exc:
        print(f"[qr] camera non disponibile: {exc}")
        return
    from kivy.uix.popup import Popup

    content = BoxLayout(orientation='vertical', spacing=6)
    preview = KvImage(size_hint_y=0.8, allow_stretch=True, keep_ratio=True)
    content.add_widget(preview)

    cam = None
    try:
        # Serve solo ad avviare il core-camera: i frame vengono letti per la decodifica
        cam = Camera(play=True, resolution=(640, 480))
    except Exception as exc:
        content.add_widget(Label(text=f"Camera non disponibile: {exc}"))

    rot_deg = _qr_display_rotation() if cam is not None else 0
    print(f"[qr] scanner avviato rot={rot_deg}")

    status = Label(text=I18N.t("scan_qr_hint"),
                   size_hint_y=None, height='36dp', font_size='12sp')
    content.add_widget(status)
    btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=4)
    btn_close = Button(text=I18N.t("close"))
    btn_box.add_widget(btn_close)
    content.add_widget(btn_box)

    popup = Popup(title=title, content=content, size_hint=(0.95, 0.9))
    btn_close.bind(on_press=popup.dismiss)

    _tex = {}

    def _render(img):
        """Anteprima in scala di grigi raddrizzata in portrait."""
        disp = img
        if rot_deg:
            disp = disp.rotate(-rot_deg, expand=True)
        rgb = disp.convert('RGB')
        w, h = rgb.size
        tex = _tex.get('tex')
        if tex is None or list(tex.size) != [w, h]:
            tex = Texture.create(size=(w, h), colorfmt='rgb')
            _tex['tex'] = tex
            preview.texture = tex
        tex.blit_buffer(rgb.tobytes(), colorfmt='rgb', bufferfmt='ubyte')
        preview.canvas.ask_update()

    def _grab(_dt):
        if cam is None or not popup.parent:
            return True
        try:
            img = _qr_frame_L(cam)
            if img is None:
                return True
            code = _qr_decode(img)
            if code:
                print(f"[qr] decodificato {img.size}: {code[:40]}")
                status.text = f"Letto: {code[:22]}..."
                popup.dismiss()
                try:
                    on_result(code)
                except Exception as exc:
                    print(f"[qr] errore callback: {exc}")
                return False
            try:
                _render(img)
            except Exception as exc:
                print(f"[qr] render errore: {exc}")
        except ImportError as exc:
            status.text = f"Libreria mancante: {exc}"
            return False
        except Exception as exc:
            status.text = f"{I18N.t('error')}: {str(exc)[:40]}"
        return True

    ev = Clock.schedule_interval(_grab, 0.4)

    def _cleanup(*_a):
        try:
            ev.cancel()
        except Exception:
            pass
        try:
            if cam is not None:
                cam.play = False
        except Exception:
            pass

    popup.bind(on_dismiss=_cleanup)
    popup.open()


def run_async(app, label, fn, on_done=None, status_label=None, guard=False):
    """Esegue ``fn()`` in un thread background e torna sul thread UI.

    Evita che le operazioni Reticulum (attesa link/risposta, fino a 60-90s)
    blocchino la UI di Kivy. Il risultato viene passato a ``on_done`` sul
    thread grafico (via ``Clock.schedule_once``), unico modo thread-safe.
    Con ``guard=True`` impedisce esecuzioni concorrenti (utile per le
    operazioni che scrivono stato, tipo invio transazioni).
    """
    import threading
    from kivy.clock import Clock

    if guard and getattr(app, '_op_busy', False):
        if status_label is not None:
            status_label.text = I18N.t("op_in_progress")
        return
    if guard:
        app._op_busy = True
    if status_label is not None:
        status_label.text = f"{label}…"

    def worker():
        try:
            result = fn()
        except Exception as exc:
            result = {"success": False, "message": str(exc)}

        def finish(dt):
            if guard:
                app._op_busy = False
            if on_done is not None:
                try:
                    on_done(result)
                except Exception as exc:
                    print(f"[ui] on_done: {exc}")

        Clock.schedule_once(finish, 0)

    threading.Thread(target=worker, daemon=True).start()


class HomeScreen(Screen):
    """Schermata principale"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self.balance = "--.--"
        self.address = ""
        
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        # Header (verticale: titolo / versione / refresh)
        header = BoxLayout(orientation='vertical', size_hint_y=0.17, spacing=2)
        header.add_widget(Label(text="PAX WALLET", font_size='22sp', bold=True))
        header.add_widget(Label(text=f"{I18N.t('version', 'Versione')} {VERSION}",
                                font_size='11sp', color=(0.5, 0.5, 0.5, 1)))
        btn_refresh = Button(text=I18N.short("refresh", "Aggiorna"), font_size='13sp',
                             size_hint_y=None, height='36dp')
        btn_refresh.bind(on_press=lambda *_: self.app.refresh_home())
        header.add_widget(btn_refresh)
        layout.add_widget(header)
        
        # Balance
        self._last_balance = None
        self._last_crypto = None
        self._last_rates = {}
        balance_card = BoxLayout(orientation='vertical', size_hint_y=0.3, padding=10, spacing=5)
        bal_row = BoxLayout(size_hint_y=None, height='44dp', spacing=6)
        self.balance_label = Label(text=self.balance, font_size='32sp', bold=True)
        self.eye_btn = Button(text="Nasc.", font_size='11sp', size_hint_x=None, width='72dp')
        self.eye_btn.bind(on_press=self._toggle_hide_balance)
        bal_row.add_widget(self.balance_label)
        bal_row.add_widget(self.eye_btn)
        balance_card.add_widget(bal_row)
        self.fiat_label = Label(text="", font_size='14sp', size_hint_y=None, height='20dp',
                                color=(0.6, 0.85, 0.6, 1))
        balance_card.add_widget(self.fiat_label)
        self.address_label = Label(text=self.address, font_size='9sp',
                                   size_hint_y=None, height='18dp',
                                   color=(0.5, 0.5, 0.5, 1))
        balance_card.add_widget(self.address_label)

        actions_row = BoxLayout(size_hint_y=None, height='36dp', spacing=4)
        self.share_btn = Button(text=I18N.t("share", "Share"), font_size='12sp')
        self.share_btn.bind(on_press=self.share_qr)
        self.save_btn = Button(text=I18N.t("save"), font_size='12sp')
        self.save_btn.bind(on_press=self.save_qr)
        self.qr_btn = Button(text=I18N.t("receive_qr"), font_size='12sp')
        self.qr_btn.bind(on_press=self.show_receive_qr)
        self.copy_btn = copy_button(lambda: self.address, height=None,
                                    label=I18N.t("copy", "Copia"))
        actions_row.add_widget(self.share_btn)
        actions_row.add_widget(self.save_btn)
        actions_row.add_widget(self.qr_btn)
        actions_row.add_widget(self.copy_btn)
        balance_card.add_widget(actions_row)
        layout.add_widget(balance_card)
        
        # Actions (2x2)
        actions = BoxLayout(orientation='vertical', size_hint_y=0.24, spacing=5)
        row1 = BoxLayout(spacing=5)
        row2 = BoxLayout(spacing=5)
        btn_send = Button(text=I18N.short('send', 'Send'))
        btn_send.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'send'))
        btn_token = Button(text=I18N.short('send_token', 'Token'))
        btn_token.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'send_token'))
        btn_history = Button(text=I18N.short('history', 'History'))
        btn_history.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'history'))
        btn_trustline = Button(text=I18N.short('trustline', 'Trustline'))
        btn_trustline.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'trustline'))
        row1.add_widget(btn_send)
        row1.add_widget(btn_token)
        row2.add_widget(btn_history)
        row2.add_widget(btn_trustline)
        actions.add_widget(row1)
        actions.add_widget(row2)
        layout.add_widget(actions)
        
        # Navigation
        nav = BoxLayout(size_hint_y=0.08)
        nav_buttons = [
            (I18N.short('dashboard', 'Home'), "home"),
            (I18N.short('wallet', 'Wallet'), "wallet"),
            (I18N.short('address_book', 'Contacts'), "address_book"),
            (I18N.short('reticulum', 'Reticulum'), "reticulum"),
            (I18N.short('settings', 'Settings'), "settings"),
        ]
        for text, screen in nav_buttons:
            btn = Button(text=text, font_size='10sp')
            btn.bind(on_press=lambda x, s=screen: setattr(self.app, 'current_screen', s))
            nav.add_widget(btn)
        layout.add_widget(nav)
        self.add_widget(layout)
    
    def _qr_png_path(self):
        """Genera (o rigenera) il PNG del QR del mio indirizzo e ritorna il percorso."""
        import qrcode
        from paths import data_file
        p = str(data_file(f"qr_{self.address[-8:]}.png", migrate=False))
        qrcode.make(self.address).save(p)
        return p

    def _qr_png_bytes(self):
        try:
            with open(self._qr_png_path(), 'rb') as f:
                return f.read()
        except Exception as exc:
            print(f"[qr] png: {exc}")
            return None

    def _qr_feedback(self, msg):
        """Mostra un breve messaggio al posto dell'indirizzo (poi ripristina)."""
        try:
            self.address_label.text = str(msg)
            Clock.schedule_once(
                lambda _dt: setattr(self.address_label, 'text', self.address), 2.5)
        except Exception as exc:
            print(f"[qr] feedback: {exc}")

    def _qr_to_gallery(self):
        """Salva il QR in MediaStore (Galleria, Pictures/PaxWallet). Ritorna l'URI o None."""
        if not self.address:
            return None
        try:
            from jnius import autoclass
            from android import mActivity
            png = self._qr_png_bytes()
            if not png:
                return None
            Uri = autoclass('android.net.Uri')
            ContentValues = autoclass('android.content.ContentValues')
            resolver = mActivity.getContentResolver()
            values = ContentValues()
            # Nomi colonna letterali di MediaStore.MediaColumns (robusti in jnius)
            values.put("title", f"paxwallet_qr_{self.address[-8:]}.png")
            values.put("mime_type", "image/png")
            values.put("relative_path", "Pictures/PaxWallet")
            collection = Uri.parse("content://media/external/images/media")
            uri = resolver.insert(collection, values)
            if uri is None:
                return None
            stream = resolver.openOutputStream(uri)
            for b in png:
                stream.write(b)
            stream.flush()
            stream.close()
            return uri
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"[qr] gallery: {exc}")
            return None

    def _qr_save_external(self):
        """Fallback: salva il QR nella cartella esterna dell'app (raggiungibile dal file manager)."""
        try:
            import os
            from jnius import autoclass
            from android import mActivity
            Environment = autoclass('android.os.Environment')
            ext = mActivity.getExternalFilesDir(Environment.DIRECTORY_PICTURES)
            if ext is None:
                return None
            outdir = os.path.join(ext.getAbsolutePath(), "PaxWallet")
            os.makedirs(outdir, exist_ok=True)
            outpath = os.path.join(outdir, f"paxwallet_qr_{self.address[-8:]}.png")
            png = self._qr_png_bytes()
            if png:
                with open(outpath, 'wb') as f:
                    f.write(png)
                return outpath
        except Exception as exc:
            print(f"[qr] external: {exc}")
        return None

    def save_qr(self, *args):
        """Salva il QR nella Galleria (fallback: cartella esterna dell'app)."""
        if not self.address:
            return
        uri = self._qr_to_gallery()
        if uri is not None:
            self._qr_feedback(I18N.t("qr_saved", "Saved to Gallery"))
            return
        path = self._qr_save_external()
        if path:
            self._qr_feedback(I18N.t("qr_saved", "Saved") + f": {path}")
        else:
            self._qr_feedback(str(I18N.t("error")))

    def share_qr(self, *args):
        """Condividi il QR tramite lo share sheet Android."""
        if not self.address:
            return
        try:
            from jnius import autoclass, cast
            from android import mActivity
            Intent = autoclass('android.content.Intent')
            JString = autoclass('java.lang.String')
            uri = self._qr_to_gallery()
            if uri is None:
                raise RuntimeError("media uri null")
            intent = Intent()
            intent.setAction(Intent.ACTION_SEND)
            intent.setType("image/png")
            intent.putExtra(Intent.EXTRA_STREAM, cast('android.os.Parcelable', uri))
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            title = JString(I18N.t("share_qr", "Share QR"))
            chooser = Intent.createChooser(
                intent, cast('java.lang.CharSequence', title))
            mActivity.startActivity(chooser)
        except Exception as exc:
            print(f"[qr] share: {exc}")
            self._qr_feedback(f"{I18N.t('share_failed', I18N.t('error'))}: {str(exc)[:30]}")

    def show_receive_qr(self, *args):
        """Mostra il QR del mio indirizzo (per ricevere pagamenti)."""
        if not self.address:
            return
        from kivy.uix.popup import Popup
        from kivy.uix.image import Image as KvImage

        qr_path = None
        try:
            qr_path = self._qr_png_path()
        except Exception as exc:
            print(f"[qr] generazione non disponibile: {exc}")

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        if qr_path:
            content.add_widget(KvImage(source=qr_path, allow_stretch=True,
                                       keep_ratio=True, size_hint_y=None,
                                       height='380dp'))
        else:
            content.add_widget(Label(text=I18N.t("qr_not_available")))
        content.add_widget(Label(text=self.address, font_size='10sp',
                                 size_hint_y=None, height='36dp'))
        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=4)
        btn_share = Button(text=I18N.t("share", "Share"))
        btn_share.bind(on_press=lambda *_: self.share_qr())
        btn_save = Button(text=I18N.t("save"))
        btn_save.bind(on_press=lambda *_: self.save_qr())
        btn_copy = copy_button(lambda: self.address, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_share)
        btn_box.add_widget(btn_save)
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)

        popup = Popup(title=I18N.t("receive_scan_qr"), content=content,
                      size_hint=(0.9, 0.9))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def update_balance(self, balance, crypto, rates=None):
        self._last_balance = balance
        self._last_crypto = crypto
        self._last_rates = rates or {}
        self._render_balance()

    def _render_balance(self):
        bal = self._last_balance
        crypto = self._last_crypto or "XRP"
        rates = self._last_rates or {}
        prefs = getattr(self.app, "_prefs", {}) or {}
        hidden = bool(prefs.get("hide_balance", False))
        unit = prefs.get("balance_unit", "unit")
        cur = prefs.get("balance_currency", "none")
        try:
            self.eye_btn.text = "Mostra" if hidden else "Nasc."
        except Exception:
            pass
        if bal is None:
            self.balance_label.text = "--.--"
            self.fiat_label.text = ""
            return
        if hidden:
            self.balance_label.text = "••••••"
            self.fiat_label.text = ""
            return
        try:
            b = float(bal)
        except Exception:
            b = 0.0
        if crypto == "XLM":
            if unit in ("drops", "stroops"):
                self.balance_label.text = f"{int(round(b * 10_000_000)):,} stroops"
            else:
                self.balance_label.text = f"{b:.6f} XLM"
        else:
            if unit == "drops":
                self.balance_label.text = f"{int(round(b * 1_000_000)):,} drops"
            else:
                self.balance_label.text = f"{b:.6f} XRP"
        if cur in ("eur", "usd"):
            rate = rates.get(f"{crypto.lower()}_{cur}")
            if rate:
                self.fiat_label.text = f"≈ {b * float(rate):,.2f} {cur.upper()}"
            else:
                self.fiat_label.text = "≈ ─"
        else:
            self.fiat_label.text = ""

    def _toggle_hide_balance(self, *args):
        prefs = load_prefs()
        prefs["hide_balance"] = not bool(prefs.get("hide_balance", False))
        save_prefs(prefs)
        self.app._prefs = prefs
        self._render_balance()
    
    def update_address(self, address):
        print(f"ADDRESS: {address}")
        self.address = address
        self.address_label.text = address


class WalletScreen(Screen):
    """Gestione wallet"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        # Header
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("wallet", "Portafoglio"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)
        
        # Lista wallet
        self._selected_wallet = None
        self.wallet_rows = BoxLayout(orientation='vertical', size_hint_y=None,
                                     spacing=dp(4))
        self.wallet_rows.bind(minimum_height=self.wallet_rows.setter('height'))
        scroll = ScrollView(size_hint_y=0.6)
        scroll.add_widget(self.wallet_rows)
        layout.add_widget(scroll)

        self.wallet_status = Label(text="", size_hint_y=None, height='20dp',
                                   color=(0.8, 0.8, 0.8, 1))
        layout.add_widget(self.wallet_status)
        
        # Actions (2x2)
        actions = BoxLayout(orientation='vertical', size_hint_y=0.32, spacing=5)
        row1 = BoxLayout(spacing=5)
        row2 = BoxLayout(spacing=5)
        row3 = BoxLayout(spacing=5)
        btn_create = Button(text=I18N.t("create_wallet"))
        btn_create.bind(on_press=self.create_wallet)
        btn_import = Button(text=I18N.t("import_wallet"))
        btn_import.bind(on_press=self.import_wallet)
        btn_info = Button(text=I18N.t("wallet_info"))
        btn_info.bind(on_press=self.wallet_info)
        btn_remove = Button(text=I18N.t("remove"))
        btn_remove.bind(on_press=self.remove_wallet_popup)
        row1.add_widget(btn_create)
        row1.add_widget(btn_import)
        row2.add_widget(btn_info)
        row2.add_widget(btn_remove)
        btn_faucet = Button(text=I18N.t("faucet"))
        btn_faucet.bind(on_press=self.fund_testnet)
        btn_export = Button(text=I18N.t("export_seed"))
        btn_export.bind(on_press=self.export_seed)
        row3.add_widget(btn_faucet)
        row3.add_widget(btn_export)
        actions.add_widget(row1)
        actions.add_widget(row2)
        actions.add_widget(row3)
        layout.add_widget(actions)
        
        self.add_widget(layout)
        self.refresh_wallets()
    
    def on_pre_enter(self, *args):
        self.refresh_wallets()

    def refresh_wallets(self):
        if not self.app.backend:
            return
        self.wallet_rows.clear_widgets()
        wallets = self.app.backend.list_wallets()
        if not wallets:
            self.wallet_status.text = I18N.t("no_wallets_saved")
            return
        for w in wallets:
            marker = "> " if w.get("is_active") else "  "
            addr = w.get("address") or w.get("address_short", "")
            btn = Button(
                text=f"{marker}{w['name']}   [{w['crypto']}/{w['network']}]\n{addr}",
                size_hint_y=None, height=dp(66),
                halign='left', valign='middle', font_size='11sp',
            )
            btn.bind(size=lambda inst, val: setattr(inst, 'text_size', (val[0] - dp(8), None)))
            btn.bind(on_release=lambda _b, name=w['name']: self._activate_wallet(name))
            self.wallet_rows.add_widget(btn)
        self.wallet_status.text = f"{len(wallets)} wallet salvati"
    
    def create_wallet(self, instance):
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.textinput import TextInput
        
        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        name_input = TextInput(hint_text=I18N.t("wallet_name"), multiline=False,
                               size_hint_y=None, height='44dp')
        crypto_input = TextInput(text="XRP", hint_text="XRP/XLM", multiline=False,
                                 size_hint_y=None, height='44dp')
        network_input = TextInput(text="testnet", hint_text="testnet/mainnet",
                                  multiline=False, size_hint_y=None, height='44dp')

        content.add_widget(Label(text=I18N.t("create_wallet"), size_hint_y=None, height='24dp'))
        content.add_widget(name_input)
        content.add_widget(Label(text=I18N.t("crypto"), size_hint_y=None, height='24dp'))
        content.add_widget(crypto_input)
        content.add_widget(Label(text=I18N.t("network"), size_hint_y=None, height='24dp'))
        content.add_widget(network_input)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_create = Button(text=I18N.t("create"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_create)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)
        
        popup = Popup(title=I18N.t("create_wallet"), content=content, size_hint=(0.95, 0.9))
        
        def do_create(instance):
            if self.app.backend is None:
                content.add_widget(Label(text=I18N.t("unlock_first"), color=(1, 0, 0, 1)))
                return
            name = name_input.text or "default"
            crypto = crypto_input.text.upper() or "XRP"
            network = network_input.text.lower() or "testnet"
            result = self.app.backend.create_wallet(name, crypto, network)
            if result.get("success"):
                popup.dismiss()
                self.refresh_wallets()
                self.app.home_screen.update_address(result.get('address', ''))
            else:
                content.add_widget(Label(text=f"{result.get('error', 'Error')}", color=(1, 0, 0, 1)))
        
        btn_create.bind(on_press=do_create)
        btn_cancel.bind(on_press=popup.dismiss)
        popup.open()
    
    def _activate_wallet(self, name):
        """Attiva il wallet toccato nella lista."""
        result = self.app.backend.switch_wallet(name)
        if result.get("success"):
            self.refresh_wallets()
            active = self.app.backend.get_active_wallet()
            self.app.home_screen.update_address(active.get('address', ''))
            self.wallet_status.text = f"Wallet attivo: {name}"
        else:
            self.wallet_status.text = result.get("message", "Switch non riuscito")

    def import_wallet(self, instance):
        """Importa un wallet da seed/mnemonic/secret numbers."""
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.textinput import TextInput

        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        seed_input = TextInput(hint_text=I18N.t("seed_mnemonic_numbers"),
                               multiline=True, size_hint_y=None, height='110dp')
        name_input = TextInput(hint_text=I18N.t("wallet_name"), multiline=False,
                               size_hint_y=None, height='44dp')
        crypto_input = TextInput(text="auto", hint_text="auto/XRP/XLM",
                                 multiline=False, size_hint_y=None, height='44dp')
        network_input = TextInput(text="testnet", hint_text="testnet/mainnet",
                                  multiline=False, size_hint_y=None, height='44dp')

        content.add_widget(Label(text=I18N.t("import_wallet"), size_hint_y=None, height='24dp'))
        content.add_widget(seed_input)
        content.add_widget(name_input)
        content.add_widget(Label(text=I18N.t("crypto"), size_hint_y=None, height='20dp'))
        content.add_widget(crypto_input)
        content.add_widget(Label(text=I18N.t("network"), size_hint_y=None, height='20dp'))
        content.add_widget(network_input)

        msg = Label(text="", size_hint_y=None, height='20dp', font_size='11sp',
                    color=(1, 0.4, 0.4, 1))
        content.add_widget(msg)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_import = Button(text=I18N.t("import"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_import)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)
        content.add_widget(Widget())

        popup = Popup(title=I18N.t("import_wallet"), content=content, size_hint=(0.95, 0.92))

        def do_import(instance):
            seed = seed_input.text.strip()
            if not seed:
                msg.text = "Seed required"
                return
            if self.app.backend is None:
                msg.text = "Unlock first"
                return
            name = name_input.text.strip() or "imported"
            crypto = (crypto_input.text.strip() or "auto").upper()
            network = (network_input.text.strip() or "testnet").lower()
            result = self.app.backend.import_wallet(seed, name, crypto, network)
            if result.get("success"):
                popup.dismiss()
                self.refresh_wallets()
                active = self.app.backend.get_active_wallet()
                self.app.home_screen.update_address(active.get("address", ""))
                self.wallet_status.text = f"Importato: {name}"
            else:
                msg.text = str(result.get("error") or result.get("message") or "Errore")[:60]

        btn_import.bind(on_press=do_import)
        btn_cancel.bind(on_press=popup.dismiss)
        popup.open()

    def wallet_info(self, instance):
        """Mostra le informazioni del wallet attivo."""
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.textinput import TextInput

        if self.app.backend is None:
            return
        result = self.app.backend.get_wallet_info()
        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        if result.get("success"):
            derived = result.get("derived_wallets") or []
            text = (
                f"Crypto: {result.get('crypto', '?')}\n"
                f"Network: {result.get('network', '?')}\n"
                f"Address: {result.get('address', '?')}\n"
                f"Seed type: {result.get('seed_type', '?')}\n"
                f"Balance: {result.get('balance', 0)}\n"
                f"Derived wallets: {len(derived)}\n"
                f"\nMnemonic:\n{result.get('mnemonic') or '-'}\n"
                f"\nSecret numbers:\n{result.get('secret_numbers') or '-'}\n"
                f"\nXRP seed: {result.get('xrp_seed') or '-'}\n"
                f"XLM seed: {result.get('stellar_seed') or '-'}\n"
                f"Private key: {result.get('private_key') or '-'}"
            )
        else:
            text = str(result.get("message", "Wallet info non disponibile"))

        info = make_scrollable_label(text, '10sp')
        content.add_widget(info)
        content.add_widget(Label(text=I18N.t("do_not_share"),
                                 size_hint_y=None, height='20dp', font_size='10sp',
                                 color=(1, 0.5, 0.4, 1)))
        btn_box = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        btn_copy = copy_button(text, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)
        popup = Popup(title=I18N.t("wallet_info"), content=content, size_hint=(0.95, 0.92))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def remove_wallet_popup(self, instance):
        """Rimuove un wallet (non quello attivo)."""
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout

        if self.app.backend is None:
            return
        wallets = self.app.backend.list_wallets() or []
        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        scroll, rows = make_scroll_list(0.85)
        content.add_widget(scroll)
        btn_close = Button(text=I18N.t("close"), size_hint_y=None, height='44dp')
        content.add_widget(btn_close)

        popup = Popup(title=I18N.t("remove_wallet"), content=content, size_hint=(0.9, 0.85))
        btn_close.bind(on_press=popup.dismiss)

        def do_remove(name):
            def _confirm():
                result = self.app.backend.remove_wallet(name)
                if result.get("success"):
                    popup.dismiss()
                    self.refresh_wallets()
                    self.wallet_status.text = f"Rimosso: {name}"
                else:
                    self.wallet_status.text = str(
                        result.get("message", "Rimozione non riuscita"))
            confirm_dialog(I18N.t("remove_wallet"),
                           f"Rimuovere il wallet '{name}'?",
                           _confirm, "Rimuovi")

        for w in wallets:
            marker = " (attivo)" if w.get("is_active") else ""
            rows.add_widget(make_list_row(
                f"{w['name']}{marker}",
                on_press=lambda _b, n=w["name"]: do_remove(n)))
        if not wallets:
            rows.add_widget(make_list_row(I18N.t("no_wallets_found")))
        popup.open()

    def fund_testnet(self, instance):
        """Richiede fondi dal faucet testnet (XLM; XRP mostra istruzioni)."""
        if self.app.backend is None:
            return

        def _run():
            result = self.app.backend.fund_testnet()
            if result.get("success"):
                self.wallet_status.text = str(result.get("message", "Fondi accreditati"))[:60]
                self.app.refresh_home()
            else:
                self.wallet_status.text = str(result.get("message", "Errore"))[:60]

        confirm_dialog(I18N.t("fund_testnet"), "Richiedere fondi dal faucet testnet?",
                       _run, "Richiedi")

    def export_seed(self, instance):
        """Mostra l'export del wallet (incluse le chiavi private)."""
        import json
        from kivy.uix.popup import Popup

        if self.app.backend is None:
            return
        result = self.app.backend.export_wallet(include_private=True)
        if result.get("success"):
            text = json.dumps(result.get("data", {}), indent=2, default=str)
        else:
            text = str(result.get("message", "Export non disponibile"))

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(Label(
            text="ATTENZIONE: contiene la chiave privata. Non condividerla.",
            size_hint_y=None, height='24dp', font_size='10sp',
            color=(1, 0.4, 0.4, 1)))
        content.add_widget(make_scrollable_label(text, '10sp'))
        btn_box = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        btn_copy = copy_button(text, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)
        popup = Popup(title=I18N.t("export_wallet"), content=content, size_hint=(0.95, 0.92))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def switch_wallet(self, instance):
        """Pulsante 'Switch Wallet': ricarica la lista (il tap sulla riga attiva)."""
        self.refresh_wallets()
        self.wallet_status.text = "Tocca un wallet per attivarlo"


class SendScreen(Screen):
    """Invia pagamento"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("send", "Invia"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)
        
        form = BoxLayout(orientation='vertical', spacing=10)
        self.address_input = TextInput(hint_text=I18N.t("address"), multiline=False,
                                       size_hint_y=None, height='44dp')
        self.amount_input = TextInput(hint_text=I18N.t("amount"), multiline=False,
                                      input_filter='float',
                                      size_hint_y=None, height='44dp')
        self.memo_input = TextInput(hint_text=I18N.t("memo_optional"), multiline=False,
                                    size_hint_y=None, height='44dp')
        form.add_widget(self.address_input)
        scan_row = BoxLayout(size_hint_y=None, height='40dp', spacing=4)
        self.scan_btn = Button(text=I18N.t("scan_qr"), font_size='12sp')
        self.scan_btn.bind(on_press=self.scan_qr)
        scan_row.add_widget(self.scan_btn)
        form.add_widget(scan_row)
        form.add_widget(self.amount_input)
        form.add_widget(self.memo_input)

        self.dest_tag_input = TextInput(hint_text=I18N.t("dest_tag_optional"),
                                        input_filter='int', multiline=False,
                                        size_hint_y=None, height='44dp')
        form.add_widget(self.dest_tag_input)

        self.net_mode = 'reticulum'
        mode_row = BoxLayout(size_hint_y=None, height='40dp', spacing=4)
        self.mode_internet_btn = Button(text=I18N.t("internet"), font_size='12sp')
        self.mode_reticulum_btn = Button(text=I18N.t("reticulum"), font_size='12sp')
        self.mode_internet_btn.bind(on_press=lambda *_: self.set_mode('internet'))
        self.mode_reticulum_btn.bind(on_press=lambda *_: self.set_mode('reticulum'))
        mode_row.add_widget(self.mode_internet_btn)
        mode_row.add_widget(self.mode_reticulum_btn)
        form.add_widget(mode_row)

        # esito SEMPRE visibile (sopra il pulsante)
        self.status_label = Label(text="", size_hint_y=None, height='44dp',
                                  font_size='13sp')
        form.add_widget(self.status_label)

        self.send_btn = Button(text=I18N.t("send_payment"), size_hint_y=None, height='48dp')
        self.send_btn.bind(on_press=self.send_payment)
        form.add_widget(self.send_btn)

        # spaziatore: in Kivy i figli a altezza fissa vengono impacchettati in
        # basso, quindi senza questo i campi finirebbero sotto la tastiera
        form.add_widget(Widget())
        layout.add_widget(form)
        self.add_widget(layout)
        self.set_mode('reticulum')
    
    def set_mode(self, mode):
        """Imposta la modalita' di invio (Internet o Reticulum)."""
        self.net_mode = mode
        on = (0.15, 0.55, 0.15, 1)
        off = (0.25, 0.25, 0.25, 1)
        try:
            self.mode_internet_btn.background_color = on if mode == 'internet' else off
            self.mode_reticulum_btn.background_color = on if mode == 'reticulum' else off
        except Exception as exc:
            print(f"[ui] set_mode: {exc}")

    def scan_qr(self, *args):
        """Scansiona il QR del destinatario con la fotocamera."""
        open_qr_scanner(lambda code: setattr(self.address_input, 'text', code))

    def send_payment(self, instance):
        """Valida i campi, stima la fee e mostra l'anteprima prima di inviare."""
        address = self.address_input.text.strip()
        if not address:
            self.status_label.text = I18N.t("address_required")
            return
        try:
            amount = float(self.amount_input.text.strip())
        except ValueError:
            self.status_label.text = I18N.t("invalid_amount")
            return
        memo = self.memo_input.text.strip()

        destination_tag = None
        tag_text = self.dest_tag_input.text.strip()
        if tag_text:
            try:
                destination_tag = int(tag_text)
            except ValueError:
                self.status_label.text = I18N.t("invalid_dest_tag")
                return

        if self.app.backend is None:
            self.status_label.text = I18N.t("unlock_first")
            return

        self._preview_and_send(address, amount, memo, destination_tag)

    def _preview_and_send(self, address, amount, memo, destination_tag):
        """Stima la fee di rete e mostra un riepilogo prima dell'invio."""
        mode = "Internet" if self.net_mode == 'internet' else "Reticulum"

        def done(est):
            est = est or {}
            unit = est.get("fee_unit") or "XRP"
            if est.get("success") and est.get("fee") is not None:
                try:
                    fee_val = float(est.get("fee"))
                except Exception:
                    fee_val = 0.0
                fee_line = f"{fee_val:.6f} {unit}"
                try:
                    total_line = f"{(float(amount) + fee_val):.6f} {unit}"
                except Exception:
                    total_line = "-"
            else:
                fee_line = I18N.t("fee_unknown", "n.d.")
                if est.get("message"):
                    fee_line += f" ({str(est.get('message'))[:40]})"
                total_line = "-"
            message = (
                f"{I18N.t('destination', 'Destinatario')}: {address}\n"
                f"{I18N.t('amount')}: {amount}\n"
                f"{I18N.t('fee')} ({I18N.t('estimated', 'stimata')}): {fee_line}\n"
                f"{I18N.t('total')}: {total_line}\n"
                f"Tag: {destination_tag if destination_tag is not None else '-'}\n"
                f"{I18N.t('memo')}: {memo or '-'}\n"
                f"Via: {mode}"
            )
            confirm_dialog(I18N.t("confirm"), message,
                           lambda: self._execute_send(address, amount, memo, destination_tag),
                           I18N.t("send_payment"))

        run_async(self.app, I18N.t("fee"), self.app.backend.get_fee_estimate,
                  on_done=done, status_label=self.status_label)

    def _execute_send(self, address, amount, memo, destination_tag):
        """Esegue il pagamento (chiamato dopo la conferma)."""
        self.send_btn.disabled = True
        self.status_label.text = I18N.t("sending")
        try:
            self.app.backend.use_internet = (self.net_mode == 'internet')
            result = self.app.backend.send_payment(
                address, amount, memo,
                encrypt_memo=False,
                destination_tag=destination_tag,
            )
            if result.get("success"):
                self.status_label.text = (
                    f"Sent! Hash: {result.get('tx_hash', 'N/A')[:16]}...")
                self.address_input.text = ""
                self.amount_input.text = ""
                self.memo_input.text = ""
                self.dest_tag_input.text = ""
            else:
                self.status_label.text = f"{result.get('message', 'Error')}"
        except Exception as exc:
            self.status_label.text = f"{str(exc)[:50]}"
        finally:
            self.send_btn.disabled = False

class HistoryScreen(Screen):
    """Storico transazioni"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("history", "Storico"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)
        
        self.history_scroll, self.history_rows = make_scroll_list(0.8)
        layout.add_widget(self.history_scroll)
        
        refresh_btn = Button(text=I18N.short("refresh", "Aggiorna"), size_hint_y=0.08)
        refresh_btn.bind(on_press=self.refresh_history)
        layout.add_widget(refresh_btn)
        
        self.add_widget(layout)
        self.refresh_history()
    
    def on_pre_enter(self, *args):
        self.refresh_history()

    def refresh_history(self, instance=None):
        if not self.app.backend:
            return
        self.history_rows.clear_widgets()
        self.history_rows.add_widget(make_list_row(I18N.t("loading_history")))
        def done(result):
            self.history_rows.clear_widgets()
            if not result.get("success"):
                self.history_rows.add_widget(
                    make_list_row(f"{I18N.t('error')}: {result.get('message', 'sconosciuto')}"))
                return
            transactions = result.get("transactions", []) or []
            crypto = result.get("crypto", "XRP")
            my_address = result.get("address", "")
            if not transactions:
                self.history_rows.add_widget(make_list_row(I18N.t("no_transactions_found")))
                return
            for tx in transactions:
                line, detail = self._describe(tx, crypto, my_address)
                self.history_rows.add_widget(make_list_row(
                    line, height=dp(44),
                    on_press=lambda _b, d=detail: self._open_detail(d)))
        run_async(self.app, I18N.short("history", "Storico"), lambda: self.app.backend.get_history(20), on_done=done)

    def _open_detail(self, text):
        """Popup con il dettaglio completo della transazione."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(make_scrollable_label(text, '11sp'))
        btn_box = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        btn_copy = copy_button(text, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)
        popup = Popup(title=I18N.t("details"), content=content,
                      size_hint=(0.95, 0.85))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def _describe(self, tx, crypto, my_address):
        """Restituisce (riga_sintetica, dettaglio_multilinea) per una transazione."""
        if crypto == "XLM":
            created_at = tx.get('created_at', '') or ''
            date_str = (created_at.replace('T', ' ').replace('Z', '')[:16]
                        if created_at else 'N/A')
            ops = (tx.get('_embedded') or {}).get('records', []) or []
            amount = 0.0
            asset = "XLM"
            from_acct = to_acct = ""
            op_type = "N/A"
            if ops:
                op = ops[0]
                op_type = op.get('type', 'N/A')
                try:
                    amount = float(op.get('amount', 0) or 0)
                except (TypeError, ValueError):
                    amount = 0.0
                asset = "XLM" if op.get('asset_type') == 'native' else op.get('asset_code', '?')
                from_acct = op.get('from', '') or op.get('funder', '')
                to_acct = op.get('to', '') or op.get('account', '')
            if to_acct and to_acct == my_address:
                direction = "IN "
            elif from_acct and from_acct == my_address:
                direction = "OUT"
            else:
                direction = "   "
            if direction.strip() == "" and op_type and op_type != "payment":
                prefix = op_type[:12]
            else:
                prefix = direction
            line = f"{prefix} {date_str} {amount:.7f} {asset}"
            detail = (
                f"Hash: {tx.get('hash', 'N/A')}\n"
                f"Data: {date_str}\n"
                f"Tipo: {op_type}\n"
                f"Importo: {amount:.7f} {asset}\n"
                f"Da: {from_acct or 'N/A'}\n"
                f"A: {to_acct or 'N/A'}\n"
                f"Fee: {tx.get('fee_charged', 'N/A')} stroops\n"
                f"Memo: {tx.get('memo', '') or '-'}\n"
                f"Ledger: {tx.get('ledger', 'N/A')}"
            )
            return line, detail

        tx_json = tx.get('tx_json') or tx.get('tx') or {}
        meta = tx.get("meta") or {}
        tx_type = tx_json.get("TransactionType", "Payment")
        delivered = meta.get("delivered_amount") if isinstance(meta, dict) else None

        def _amt_str(a):
            if isinstance(a, dict):
                try:
                    return f"{float(a.get('value', 0)):.6f} {a.get('currency', '???')}"
                except (TypeError, ValueError):
                    return str(a)
            try:
                return f"{int(a) / 1_000_000:.6f} XRP"
            except (TypeError, ValueError):
                return str(a)

        # Importo a seconda del tipo di transazione
        if tx_type == "Payment":
            amount = delivered or tx_json.get("Amount") or tx_json.get("DeliverMax") or "0"
        elif tx_type in ("EscrowCreate", "EscrowFinish", "CheckCash",
                         "PaymentChannelCreate", "PaymentChannelFund"):
            amount = (tx_json.get("Amount") or tx_json.get("DeliverMin")
                      or tx_json.get("Balance") or "0")
        elif tx_type == "TrustSet":
            amount = tx_json.get("LimitAmount") or "0"
        elif tx_type == "OfferCreate":
            amount = tx_json.get("TakerGets") or "0"
        elif tx_type == "PaymentChannelClaim":
            amount = tx_json.get("Balance") or "0"
        else:
            amount = "0"
        amount_str = _amt_str(amount) if tx_type in (
            "Payment", "EscrowCreate", "EscrowFinish", "CheckCash",
            "PaymentChannelCreate", "PaymentChannelFund", "TrustSet",
            "OfferCreate", "PaymentChannelClaim") else ""

        date_str = "N/A"
        ledger_time = tx_json.get("date", 0)
        if ledger_time:
            try:
                from datetime import datetime
                date_str = datetime.fromtimestamp(
                    ledger_time + 946684800).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass

        sender = tx_json.get("Account", "unknown")
        destination = tx_json.get("Destination", "")
        TYPE_LABELS = {
            "CheckCreate": "Check+", "CheckCash": "Check$", "CheckCancel": "Check-",
            "EscrowCreate": "Escrow+", "EscrowFinish": "Escrow$", "EscrowCancel": "Escrow-",
            "TrustSet": "TrustSet", "OfferCreate": "Offer+", "OfferCancel": "Offer-",
            "PaymentChannelCreate": "Chan+", "PaymentChannelFund": "Chan$",
            "PaymentChannelClaim": "Chan$", "AccountSet": "AcctSet",
            "SetRegularKey": "RegKey", "SignerListSet": "SignerList",
        }
        if tx_type == "Payment":
            if destination == my_address:
                prefix = "IN "
            elif sender == my_address:
                prefix = "OUT"
            else:
                prefix = "   "
        else:
            prefix = TYPE_LABELS.get(tx_type, tx_type[:9])
        line = f"{prefix} {date_str} {amount_str}".rstrip()

        fee = tx_json.get("Fee", "0")
        try:
            fee_str = f"{int(fee) / 1_000_000:.6f} XRP"
        except (TypeError, ValueError):
            fee_str = str(fee)
        result_code = meta.get("TransactionResult", "N/A") if isinstance(meta, dict) else "N/A"
        detail = (
            f"Hash: {tx.get('hash', tx_json.get('hash', 'N/A'))}\n"
            f"Tipo: {tx_type}\n"
            f"Data: {date_str}\n"
            f"Importo: {amount_str or '-'}\n"
            f"Da: {sender}\n"
            f"A: {destination or '-'}\n"
            f"Fee: {fee_str}\n"
            f"Sequence: {tx_json.get('Sequence', 'N/A')}\n"
            f"Ledger: {tx_json.get('ledger_index', 'N/A')}\n"
            f"Result: {result_code}"
        )
        # Dettagli specifici per tipo
        extra = []
        try:
            if tx_type == "TrustSet" and tx_json.get("LimitAmount"):
                extra.append(f"Limite: {_amt_str(tx_json.get('LimitAmount'))}")
            if tx_type == "OfferCreate":
                if tx_json.get("TakerGets"):
                    extra.append(f"Gets: {_amt_str(tx_json.get('TakerGets'))}")
                if tx_json.get("TakerPays"):
                    extra.append(f"Pays: {_amt_str(tx_json.get('TakerPays'))}")
            if tx_type in ("CheckCreate", "EscrowCreate") and tx_json.get("SendMax"):
                extra.append(f"SendMax: {_amt_str(tx_json.get('SendMax'))}")
            if tx_json.get("Expiration"):
                extra.append(f"Expiration: {tx_json.get('Expiration')}")
            if tx_type in ("EscrowCreate", "EscrowFinish"):
                if tx_json.get("FinishAfter"):
                    extra.append(f"FinishAfter: {tx_json.get('FinishAfter')}")
                if tx_json.get("CancelAfter"):
                    extra.append(f"CancelAfter: {tx_json.get('CancelAfter')}")
        except Exception:
            pass
        if extra:
            detail += "\n" + "\n".join(extra)
        memos = tx_json.get("Memos") or []
        if memos:
            try:
                memo_data = (memos[0].get("Memo") or {}).get("MemoData", "")
                if memo_data:
                    try:
                        memo_txt = bytes.fromhex(memo_data).decode('utf-8', 'ignore')
                    except ValueError:
                        memo_txt = memo_data
                    detail += f"\nMemo: {memo_txt[:80]}"
            except Exception:
                pass
        return line, detail


def _format_gateway_info(peer):
    """Formatta in righe leggibili il dict di un gateway (peer) ricevuto dal backend."""
    import time as _t
    lines = []
    lines.append(f"{I18N.t('gateway')}: {peer.get('name') or 'UNKNOWN'}")
    if peer.get("gateway_id"):
        lines.append(f"ID: {peer.get('gateway_id')}")
    if peer.get("identity_hash"):
        lines.append(f"Identity: {peer.get('identity_hash')}")
    head = []
    if peer.get("hops") is not None:
        head.append(f"hops {peer.get('hops')}")
    lat = peer.get("latency_ms")
    if lat is not None:
        try:
            head.append(f"{round(float(lat), 1)} ms")
        except Exception:
            head.append(f"{lat} ms")
    head.append(I18N.t("online") if peer.get("is_online") else I18N.t("offline", "offline"))
    lines.append(" · ".join(head))
    inet = "INET ON" if peer.get("has_internet") else "INET OFF"
    te, tr = peer.get("tor_enabled", False), peer.get("tor_reachable", False)
    tor = "TOR ON" if (te and tr) else ("TOR !" if te else "TOR OFF")
    lines.append(f"{inet} · {tor}")
    xrp = "OK" if peer.get("xrp_reachable") else "X"
    xlm = "OK" if peer.get("stellar_reachable") else "X"
    xl = peer.get("xrp_latency_ms")
    ml = peer.get("stellar_latency_ms")
    xrp_s = "XRP " + xrp + (f" {round(float(xl), 0)}ms" if xl is not None else "")
    xlm_s = "XLM " + xlm + (f" {round(float(ml), 0)}ms" if ml is not None else "")
    lines.append(f"{xrp_s} · {xlm_s}")
    assets = peer.get("assets") or []
    if isinstance(assets, list) and assets:
        lines.append(f"{I18N.t('assets')}: " + ", ".join(str(a) for a in assets))
    networks = peer.get("networks") or []
    if isinstance(networks, list) and networks:
        lines.append(f"{I18N.t('networks')}: " + ", ".join(str(n) for n in networks))
    fee = peer.get("fee")
    if fee not in (None, "", "N/A"):
        lines.append(f"{I18N.t('fee')}: {fee} {peer.get('fee_asset') or ''}".rstrip())
    parts = []
    if peer.get("reputation") is not None:
        parts.append(f"{I18N.t('rep')} {peer.get('reputation')}")
    if peer.get("reliability") is not None:
        try:
            parts.append(f"{I18N.t('rel')} {round(float(peer.get('reliability')), 2)}")
        except Exception:
            parts.append(f"{I18N.t('rel')} {peer.get('reliability')}")
    if parts:
        lines.append(" · ".join(parts))
    radio = []
    for key, lab in (("rssi", "RSSI"), ("snr", "SNR"), ("quality", "Q"), ("interface", "Iface")):
        v = peer.get(key)
        if v not in (None, "", 0):
            radio.append(f"{lab} {v}")
    if radio:
        lines.append(" · ".join(radio))
    ls = peer.get("last_seen")
    if ls:
        try:
            ago = int(max(0, _t.time() - float(ls)))
            seen = f"{ago}s" if ago < 120 else (f"{ago // 60}m" if ago < 7200 else f"{ago // 3600}h")
            lines.append(f"{I18N.t('last_seen')}: {seen}")
        except Exception:
            pass
    return lines


class ReticulumScreen(Screen):
    """Reticulum: peer, metrics, gateway, identita'."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self.gateways = []

        layout = BoxLayout(orientation='vertical', padding=10, spacing=8)
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short('reticulum', 'Reticulum'),
                                font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)

        self.status_label = Label(text=I18N.t("status") + ": -", size_hint_y=None, height='24dp',
                                  font_size='11sp')
        layout.add_widget(self.status_label)

        self.peer_scroll, self.peer_rows = make_scroll_list(0.42)
        layout.add_widget(self.peer_scroll)

        actions = BoxLayout(orientation='vertical', size_hint_y=0.45, spacing=4)
        for pair in (
            ((I18N.t("discover_gateways"), self.discover_peers), (I18N.t("discover_wallets"), self.discover_wallets)),
            ((I18N.t("peer_metrics"), self.peer_metrics), (I18N.t("test_gateways"), self.test_gateways)),
            ((I18N.t("start_gateway"), self.start_gateway), (I18N.t("stop_gateway"), self.stop_gateway)),
            ((I18N.t("reticulum_status"), self.show_identity), (I18N.short("refresh", "Aggiorna"), self.discover_peers)),
        ):
            row = BoxLayout(spacing=4)
            for label, handler in pair:
                btn = Button(text=label, font_size='12sp')
                btn.bind(on_press=handler)
                row.add_widget(btn)
            actions.add_widget(row)
        layout.add_widget(actions)

        self.add_widget(layout)

    def discover_peers(self, instance=None):
        """Cerca i gateway visibili su Reticulum (in background)."""
        if not self.app.backend:
            return
        def done(result):
            self.gateways = result.get("gateways", []) or []
            self.peer_rows.clear_widgets()
            if not self.gateways:
                self.peer_rows.add_widget(make_list_row(I18N.t("no_peers_found")))
            for gw in self.gateways:
                text = f"{gw.get('name', 'Unknown')} (hops: {gw.get('hops', '?')})"
                self.peer_rows.add_widget(make_list_row(
                    text, on_press=lambda _b, g=gw: self._gateway_actions(g)))
            self.status_label.text = f"{I18N.t('found')}: {len(self.gateways)} {I18N.t('peers')}"
        run_async(self.app, I18N.t("discover_gateways"), self.app.backend.discover_gateways,
                  on_done=done, status_label=self.status_label)

    def _gateway_actions(self, gw):
        """Azioni su un gateway scoperto."""
        from kivy.uix.popup import Popup

        gw_id = gw.get('gateway_id', '') or ''
        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(Label(text=f"{gw.get('name', '?')}\n{gw_id[:40]}",
                                 size_hint_y=None, height='48dp', font_size='11sp'))

        btn_info = Button(text=I18N.t("info_gateway"), size_hint_y=None, height='46dp')
        btn_remove = Button(text=I18N.t("remove_gateway"), size_hint_y=None, height='46dp')
        btn_copy_id = copy_button(gw_id, height='46dp')
        btn_close = Button(text=I18N.t("close"), size_hint_y=None, height='46dp')
        for b in (btn_info, btn_copy_id, btn_remove, btn_close):
            content.add_widget(b)
        content.add_widget(Widget())

        popup = Popup(title=I18N.t("gateway"), content=content, size_hint=(0.95, 0.6))
        btn_close.bind(on_press=popup.dismiss)

        def do_info(*_a):
            popup.dismiss()
            def done(result):
                if isinstance(result, dict):
                    peer = result.get("peer")
                    if isinstance(peer, dict) and peer:
                        lines = _format_gateway_info(peer)
                    else:
                        lines = [str(result.get("message") or I18N.t("no_data"))]
                else:
                    lines = [str(result)]
                self._show_text(I18N.t("info_gateway"), "\n".join(lines))
                self.status_label.text = I18N.t("info_done")
            run_async(self.app, I18N.t("info_gateway"),
                      lambda: self.app.backend.request_gateway_info(gw_id),
                      on_done=done, status_label=self.status_label)

        def do_remove(*_a):
            popup.dismiss()
            confirm_dialog(I18N.t("remove_gateway"), f"{I18N.t('remove')} {gw_id[:24]}?",
                           self._remove_gateway_id(gw_id), I18N.t("remove"))

        btn_info.bind(on_press=do_info)
        btn_remove.bind(on_press=do_remove)
        popup.open()


    def _remove_gateway_id(self, gw_id):
        def _run():
            result = self.app.backend.remove_gateway(gw_id)
            if isinstance(result, dict) and result.get("success"):
                self.status_label.text = I18N.t("gateway_removed")
                self.discover_peers()
            else:
                msg = result.get("message", "Errore") if isinstance(result, dict) else str(result)
                self.status_label.text = str(msg)[:50]
        return _run

    def _show_text(self, title, text):
        """Popup di solo testo."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(make_scrollable_label(text, '11sp'))
        btn_box = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        btn_copy = copy_button(text, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)
        popup = Popup(title=title, content=content, size_hint=(0.95, 0.8))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def discover_wallets(self, instance=None):
        """Wallets annunciati su Reticulum (in background)."""
        if not self.app.backend:
            return
        def done(result):
            wallets = result.get("wallets", []) or []
            lines = [f"{I18N.t('total')}: {result.get('count', len(wallets))}"]
            for w in wallets[:25]:
                lines.append(f"{w.get('name', '?')} - {str(w.get('wallet_id', ''))[:20]} "
                             f"(hops {w.get('hops', '?')})")
            if len(lines) == 1:
                lines.append(str(result.get("message", I18N.t("no_wallets_announced"))))
            self._show_text(I18N.t("wallets_announced"), "\n".join(lines))
            self.status_label.text = I18N.t("wallets_done")
        run_async(self.app, I18N.t("discover_wallets"), self.app.backend.discover_wallets,
                  on_done=done, status_label=self.status_label)
    def peer_metrics(self, instance=None):
        """Metriche dei peer conosciuti (come la CLI desktop)."""
        if not self.app.backend:
            return
        import time as _t
        def done(result):
            peers = result.get("peers", []) or []
            stats = result.get("stats", {}) or {}
            lines = [f"{I18N.t('peer_metrics')} — {result.get('count', len(peers))} {I18N.t('peers')}"]
            if stats:
                parts = []
                if stats.get('total_peers'): parts.append(f"{I18N.t('total')} {stats.get('total_peers')}")
                if stats.get('online_peers'): parts.append(f"{I18N.t('online')} {stats.get('online_peers')}")
                if stats.get('xrp_peers'): parts.append(f"XRP {stats.get('xrp_peers')}")
                if stats.get('stellar_peers'): parts.append(f"XLM {stats.get('stellar_peers')}")
                if stats.get('tor_peers'): parts.append(f"{I18N.t('tor')} {stats.get('tor_peers')}")
                if stats.get('avg_latency_ms'): parts.append(f"{I18N.t('avg_latency')} {round(stats.get('avg_latency_ms'), 0)}ms")
                if parts:
                    lines.append("  " + " | ".join(parts))
            lines.append("─" * 46)
            for idx, p in enumerate(peers[:25], 1):
                name = str(p.get('name') or 'UNKNOWN')[:18]
                sc = round(p.get('_score', 0))
                rel = round(p.get('reliability', 0) or 0, 2)
                rep = p.get('reputation', 50)
                hops = p.get('hops', '?')
                rtt = p.get('latency_ms')
                rtt_s = f"{rtt:.0f}ms" if rtt is not None else "?ms"
                xrp = "OK" if p.get('xrp_reachable') else "X"
                xlm = "OK" if p.get('stellar_reachable') else "X"
                net = "INET" if p.get('has_internet') else "RNS"
                te, tr = p.get('tor_enabled', False), p.get('tor_reachable', False)
                tor = "TOR" if (te and tr) else ("TOR!" if te else "-")
                assets = p.get('assets') or []
                if isinstance(assets, list):
                    assets_s = ", ".join(str(a) for a in assets[:3])
                    if len(assets) > 3:
                        assets_s += f" +{len(assets) - 3}"
                else:
                    assets_s = str(assets)[:20]
                ls = p.get('last_seen') or 0
                if ls:
                    ago = int(max(0, _t.time() - ls))
                    seen_s = f"{ago}s" if ago < 120 else (f"{ago // 60}m" if ago < 7200 else f"{ago // 3600}h")
                else:
                    seen_s = "?"
                lines.append(f"{idx:>2}. {name}  {I18N.t('score')} {sc}  {I18N.t('rel')} {rel}  {I18N.t('rep')} {rep}")
                lines.append(f"    hops {hops} · {I18N.t('rtt_short')} {rtt_s} · XRP {xrp} · XLM {xlm} · {I18N.t('internet')} {net} · TOR {tor}")
                extra = f"    {I18N.t('assets')}: {assets_s}" if assets_s else ""
                if extra:
                    extra += f" · {I18N.t('last_seen')} {seen_s}"
                else:
                    extra = f"    {I18N.t('last_seen')} {seen_s}"
                lines.append(extra)
            if peers:
                b = peers[0]
                lines.append("─" * 46)
                lines.append(f"{I18N.t('best_peer')}: {str(b.get('name') or 'UNKNOWN')[:18]}  {I18N.t('score')} {round(b.get('_score', 0))}  {I18N.t('rel')} {round(b.get('reliability', 0) or 0, 2)}  {I18N.t('rep')} {b.get('reputation', 50)}")
            else:
                lines.append(str(result.get("message", I18N.t("no_peers_found"))))
            self._show_text(I18N.t("peer_metrics"), "\n".join(lines))
            self.status_label.text = I18N.t("peer_metrics_done")
        run_async(self.app, I18N.t("peer_metrics"), self.app.backend.get_peer_metrics,
                  on_done=done, status_label=self.status_label)
    def test_gateways(self, instance=None):
        """Testa tutti i gateway attivi (come la CLI desktop)."""
        if not self.app.backend:
            return
        def done(result):
            results = result.get("results", []) or []
            if not results:
                self._show_text(I18N.t("test_gateways"), str(result.get("message", I18N.t("no_gateways_found"))))
                self.status_label.text = I18N.t("test_gateways_done")
                return
            lines = [
                f"{I18N.t('test_completed')}",
                f"{I18N.t('gateways_tested')}: {result.get('count', len(results))}",
                f"{I18N.t('responses')}: {result.get('successful', 0)}",
                "─" * 46,
            ]
            for idx, r in enumerate(results[:25], 1):
                retic = "ONLINE" if r.get("status") == "✅ ONLINE" else "OFFLINE"
                internet = f"INET {I18N.t('yes')}" if r.get("has_internet", False) else f"RNS {I18N.t('no')}"
                tor = r.get("tor_status", "—")
                hops = r.get("hops", "?")
                name = str(r.get("name") or "UNKNOWN")[:16]
                lines.append(f"{idx:>2}. {name}")
                lines.append(f"    {I18N.t('net_label')} {retic} · {I18N.t('internet')} {internet} · TOR {tor} · hops {hops}")
            lines += [
                "─" * 46,
                f"{I18N.t('legend')}:",
                f"  {I18N.t('reticulum')}: ONLINE = {I18N.t('reachable')} / OFFLINE = {I18N.t('not_reachable')}",
                f"  {I18N.t('internet')}: INET {I18N.t('yes')} = {I18N.t('has_internet')} / RNS {I18N.t('no')} = {I18N.t('no_internet')}",
                "  TOR: TOR / TOR! / -",
            ]
            self._show_text(I18N.t("test_gateways"), "\n".join(lines))
            self.status_label.text = I18N.t("test_gateways_done")
        run_async(self.app, I18N.t("test_gateways"), self.app.backend.test_all_gateways,
                  on_done=done, status_label=self.status_label)
    def show_identity(self, instance=None):
        """Stato RNS / identita' + interfacce (formato leggibile, tipo rnstatus)."""
        if not self.app.backend:
            return
        lines = []
        status = {}
        err = None
        try:
            data = self.app.backend.get_gateway_status() or {}
            status = data.get("status") or {}
            if data.get("success") is False:
                err = data.get("message")
        except Exception as exc:
            err = exc

        # Identita' / stato
        lines.append("[ RNS ]")
        lines.append("  " + I18N.t("gateway") + ": " +
                     str(status.get("gateway_name") or status.get("name") or "UNKNOWN"))
        lines.append("  GW: " + str(status.get("gateway_address") or "-"))
        lines.append("  WALLET: " + str(status.get("wallet_address") or "-"))
        gw = "ON" if status.get("gateway_running") else "OFF"
        inet = "ON" if status.get("use_internet") else "OFF"
        tor = "ON" if status.get("use_tor") else "OFF"
        lines.append("  " + I18N.t("status") + ": GW " + gw + " | Internet " + inet + " | TOR " + tor)

        # Ledger
        lines.append("")
        lines.append("[ LEDGER ]")
        xrp = "OK" if status.get("xrp_reachable") else "DOWN"
        xlm = "OK" if status.get("stellar_reachable") else "DOWN"
        xrp_ms = status.get("xrp_latency_ms")
        xlm_ms = status.get("stellar_latency_ms")
        lines.append("  XRP: " + xrp + ("  " + str(xrp_ms) + " ms" if xrp_ms is not None else ""))
        lines.append("  XLM: " + xlm + ("  " + str(xlm_ms) + " ms" if xlm_ms is not None else ""))
        lines.append("  " + I18N.t("found") + ": " + str(status.get("announces_received", 0)) +
                     " " + I18N.t("peers") + "  (GW " + str(status.get("gateway_count", 0)) +
                     " / W " + str(status.get("wallet_count", 0)) + ")")

        # Interfacce (rnstatus)
        lines.append("")
        lines.append("[ " + I18N.short("interface", "Interface").upper() + " ]")
        try:
            ifaces = self.app.backend.get_rns_interfaces() or []
        except Exception as exc:
            ifaces = []
            lines.append("  " + I18N.t("error") + ": " + str(exc))
        if not ifaces:
            lines.append("  " + I18N.t("no_data"))
        for it in ifaces:
            state = "UP" if it.get("up") else "DOWN"
            seg = "  - " + str(it.get("name", "?")) + ": " + state + ", " + str(it.get("mode") or "-")
            br = it.get("bitrate_h") or ""
            if br:
                seg += ", " + br
            if it.get("peers") is not None:
                seg += ", peers " + str(it.get("peers"))
            lines.append(seg)

        if err:
            lines.append("")
            lines.append(I18N.t("error") + ": " + str(err))
        self._show_text(I18N.t("reticulum_status"), "\n".join(lines) or I18N.t("no_data"))

    def start_gateway(self, instance=None):
        # Senza wallet sbloccato il backend (e quindi RNS) non esiste ancora
        if not self.app.backend:
            self.status_label.text = I18N.t('unlock_first')
            return
        def done(result):
            result = result or {}
            self.status_label.text = (I18N.t("gateway_started") if result.get("success")
                                      else str(result.get("message", "Errore"))[:50])
        run_async(self.app, I18N.t("start_gateway"), self.app.backend.start_gateway,
                  on_done=done, status_label=self.status_label, guard=True)

    def stop_gateway(self, instance=None):
        if not self.app.backend:
            self.status_label.text = I18N.t('unlock_first')
            return
        def done(result):
            result = result or {}
            self.status_label.text = (I18N.t("gateway_stopped") if result.get("success")
                                      else str(result.get("message", "Errore"))[:50])
        run_async(self.app, I18N.t("stop_gateway"), self.app.backend.stop_gateway,
                  on_done=done, status_label=self.status_label, guard=True)


class AddressBookScreen(Screen):
    """Rubrica indirizzi completa (ricerca, preferiti, invio, info)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self._contacts = {}

        layout = BoxLayout(orientation='vertical', padding=10, spacing=8)
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("address_book", "Rubrica"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)

        self.search_input = TextInput(hint_text=I18N.t("search_placeholder"),
                                      multiline=False, size_hint_y=None,
                                      height='40dp')
        self.search_input.bind(text=self._on_search)
        layout.add_widget(self.search_input)

        self.contact_scroll, self.contact_rows = make_scroll_list(0.68)
        layout.add_widget(self.contact_scroll)

        self.status_label = Label(text="", size_hint_y=None, height='22dp',
                                  font_size='11sp')
        layout.add_widget(self.status_label)

        btn_add = Button(text=I18N.t("add_contact"), size_hint_y=None, height='48dp')
        btn_add.bind(on_press=self.add_contact)
        layout.add_widget(btn_add)

        self.add_widget(layout)

    def on_pre_enter(self, *args):
        self.refresh_contacts()

    def _on_search(self, _inst, _value):
        self.refresh_contacts()

    def refresh_contacts(self):
        if not self.app.backend:
            return
        search = self.search_input.text.strip() or None
        result = self.app.backend.get_contacts(sort_by='name', search=search)
        contacts = result.get("contacts", []) or []
        self._contacts = {c.get("address"): c for c in contacts}
        self.contact_rows.clear_widgets()
        if not contacts:
            self.contact_rows.add_widget(make_list_row(I18N.t("no_contacts")))
            self.status_label.text = f"0 {I18N.t('contacts')}"
            return
        for c in contacts:
            star = "* " if c.get("is_favorite") else "   "
            text = (f"{star}{c.get('name', 'N/A')}  [{c.get('crypto', 'XRP')}]\n"
                    f"{str(c.get('address', ''))[:38]}")
            self.contact_rows.add_widget(make_list_row(
                text, height=dp(52),
                on_press=lambda _b, a=c.get("address"): self._open_contact(a)))
        self.status_label.text = f"{len(contacts)} contatti"

    def _open_contact(self, address):
        """Popup con dettagli e azioni del contatto."""
        from kivy.uix.popup import Popup
        from kivy.uix.gridlayout import GridLayout

        contact = self._contacts.get(address) or {}
        name = contact.get("name", "N/A")
        crypto = contact.get("crypto", "XRP")
        fav = "si" if contact.get("is_favorite") else "no"
        tags = ", ".join(contact.get("tags", []) or []) or "-"
        notes = contact.get("notes", "") or "-"

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        info = make_scrollable_label(
            (f"Name: {name}\nAddress: {address}\nCrypto: {crypto}\n"
             f"Network: {str(contact.get('network', 'mainnet')).upper()}\n"
             f"Favorite: {fav}\nTags: {tags}\nNotes: {notes}\n"
             f"TX: {contact.get('tx_count', 0)}"),
            '11sp')
        content.add_widget(info)

        grid = GridLayout(cols=2, spacing=5, size_hint_y=None, height=dp(140))

        def act(fn):
            def _cb(*_a):
                popup.dismiss()
                fn()
            return _cb

        btn_send = Button(text=I18N.t("send_to"), font_size='11sp')
        btn_send.bind(on_press=act(lambda: self.send_to(address)))
        btn_info = Button(text=I18N.t("info_address"), font_size='11sp')
        btn_info.bind(on_press=act(lambda: self.address_info(address, crypto)))
        btn_fav = Button(text=I18N.t("favorite"), font_size='11sp')
        btn_fav.bind(on_press=act(lambda: self.toggle_favorite(address)))
        btn_edit = Button(text=I18N.t("edit"), font_size='11sp')
        btn_edit.bind(on_press=act(lambda: self.edit_contact(contact)))
        for b in (btn_send, btn_info, btn_fav, btn_edit):
            grid.add_widget(b)
        content.add_widget(grid)

        row = BoxLayout(size_hint_y=None, height='44dp', spacing=5)
        btn_copy = copy_button(address, height=None, label=I18N.t("copy_address"))
        btn_del = Button(text=I18N.t("delete"), font_size='11sp')
        btn_del.bind(on_press=act(lambda: self.delete_contact(address, name)))
        btn_close = Button(text=I18N.t("close"), font_size='11sp')
        row.add_widget(btn_copy)
        row.add_widget(btn_del)
        row.add_widget(btn_close)
        content.add_widget(row)

        popup = Popup(title=name, content=content, size_hint=(0.95, 0.9))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()


    def add_contact(self, instance):
        """Aggiunge un contatto."""
        self._contact_form(None)

    def edit_contact(self, contact):
        """Modifica un contatto esistente."""
        self._contact_form(contact)

    def _contact_form(self, contact):
        from kivy.uix.popup import Popup

        contact = contact or {}
        editing = bool(contact.get("address"))

        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        address_input = TextInput(text=contact.get("address", ""),
                                  hint_text=I18N.t("address"), multiline=False,
                                  size_hint_y=None, height='44dp')
        name_input = TextInput(text=contact.get("name", ""), hint_text=I18N.t("name"),
                               multiline=False, size_hint_y=None, height='44dp')
        crypto_input = TextInput(text=contact.get("crypto", "XRP"),
                                 hint_text="XRP/XLM", multiline=False,
                                 size_hint_y=None, height='44dp')
        network_input = TextInput(text=contact.get("network", "mainnet"),
                                  hint_text="mainnet/testnet", multiline=False,
                                  size_hint_y=None, height='44dp')
        tags_input = TextInput(text=", ".join(contact.get("tags", []) or []),
                               hint_text=I18N.t("tags"),
                               multiline=False, size_hint_y=None, height='44dp')
        notes_input = TextInput(text=contact.get("notes", ""), hint_text=I18N.t("notes"),
                                multiline=True, size_hint_y=None, height='70dp')

        content.add_widget(Label(text=I18N.t("edit_contact") if editing else "Nuovo contatto",
                                 size_hint_y=None, height='24dp'))
        content.add_widget(address_input)
        content.add_widget(name_input)
        content.add_widget(crypto_input)
        content.add_widget(network_input)
        content.add_widget(tags_input)
        content.add_widget(notes_input)

        msg = Label(text="", size_hint_y=None, height='20dp', font_size='11sp',
                    color=(1, 0.4, 0.4, 1))
        content.add_widget(msg)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_ok = Button(text=I18N.t("save"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_ok)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)
        content.add_widget(Widget())

        popup = Popup(title=I18N.t("contact"), content=content, size_hint=(0.95, 0.92))
        btn_cancel.bind(on_press=popup.dismiss)

        def do_save(*_a):
            address = address_input.text.strip()
            if not address:
                msg.text = "Address required"
                return
            name = name_input.text.strip() or address[:12]
            crypto = (crypto_input.text.strip() or "XRP").upper()
            network = (network_input.text.strip() or "mainnet").lower()
            tags = [t.strip() for t in tags_input.text.split(",") if t.strip()]
            notes = notes_input.text.strip()
            is_fav = bool(contact.get("is_favorite", False))
            if self.app.backend is None:
                msg.text = "Unlock first"
                return
            result = self.app.backend.add_contact(
                address, name, crypto, network, tags, notes, is_fav)
            if result.get("success"):
                popup.dismiss()
                self.refresh_contacts()
                self.status_label.text = f"Salvato: {name}"
            else:
                msg.text = str(result.get("message", "Errore"))[:60]

        btn_ok.bind(on_press=do_save)
        popup.open()


    def toggle_favorite(self, address):
        """Aggiunge/toglie il contatto dai preferiti."""
        if self.app.backend is None:
            return
        result = self.app.backend.toggle_favorite(address)
        if result.get("success"):
            self.refresh_contacts()
            self.status_label.text = I18N.t("favorite_updated")
        else:
            self.status_label.text = str(result.get("message", "Errore"))[:40]

    def delete_contact(self, address, name=""):
        """Elimina il contatto dopo conferma."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        content.add_widget(Label(text=f"Eliminare '{name or address[:16]}'?"))
        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_yes = Button(text=I18N.t("delete"))
        btn_no = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_yes)
        btn_box.add_widget(btn_no)
        content.add_widget(btn_box)

        popup = Popup(title=I18N.t("confirm"), content=content, size_hint=(0.9, 0.35))
        btn_no.bind(on_press=popup.dismiss)

        def do_delete(*_a):
            popup.dismiss()
            result = self.app.backend.delete_contact(address)
            if result.get("success"):
                self.refresh_contacts()
                self.status_label.text = I18N.t("contact_deleted")
            else:
                self.status_label.text = str(result.get("message", "Errore"))[:40]

        btn_yes.bind(on_press=do_delete)
        popup.open()

    def send_to(self, address):
        """Apre Send con l'indirizzo del contatto precompilato."""
        send_screen = getattr(self.app, 'send_screen', None)
        if send_screen is not None:
            send_screen.address_input.text = address
            try:
                send_screen.status_label.text = f"Destinatario: {address[:16]}..."
            except Exception:
                pass
        self.app.current_screen = 'send'

    def address_info(self, address, crypto="XRP"):
        """Interroga il ledger per le info dell'indirizzo."""
        from kivy.uix.popup import Popup

        if self.app.backend is None:
            return
        result = self.app.backend.get_account_info(address, crypto)
        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        if result.get("success"):
            acc = result.get("account", {}) or {}
            lines = [f"Address: {acc.get('address', address)}"]
            for key in ("balance", "sequence", "domain", "owner_count",
                        "object_counts", "nft_count", "signers_count"):
                if key in acc:
                    lines.append(f"{key}: {acc.get(key)}")
            text = "\n".join(lines)
        else:
            text = str(result.get("message", "Info non disponibile"))

        content.add_widget(make_scrollable_label(text, '11sp'))
        btn_box = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        btn_copy = copy_button(text, height=None)
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_copy)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)
        popup = Popup(title=I18N.t("info_address"), content=content, size_hint=(0.95, 0.8))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()


class SettingsScreen(Screen):
    """Impostazioni: rete, TOR, config, lingua, password."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=8)

        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short('settings', 'Settings'),
                                font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)

        scroll = ScrollView()
        inner = BoxLayout(orientation='vertical', size_hint_y=None, spacing=8)
        inner.bind(minimum_height=inner.setter('height'))

        # Internet
        box_int = BoxLayout(size_hint_y=None, height='40dp')
        box_int.add_widget(Label(text=I18N.t("internet")))
        self.internet_status = Label(text="?")
        box_int.add_widget(self.internet_status)
        btn_internet = Button(text=I18N.short('toggle', 'Toggle'), size_hint_x=0.35)
        btn_internet.bind(on_press=self.toggle_internet)
        box_int.add_widget(btn_internet)
        inner.add_widget(box_int)

        # TOR
        box_tor = BoxLayout(size_hint_y=None, height='40dp')
        box_tor.add_widget(Label(text=I18N.t("tor")))
        self.tor_status = Label(text="?")
        box_tor.add_widget(self.tor_status)
        btn_tor = Button(text=I18N.short('toggle', 'Toggle'), size_hint_x=0.35)
        btn_tor.bind(on_press=self.toggle_tor)
        box_tor.add_widget(btn_tor)
        inner.add_widget(box_tor)

        # Porta TOR
        box_port = BoxLayout(size_hint_y=None, height='40dp', spacing=4)
        box_port.add_widget(Label(text=I18N.short('tor_port', 'TOR port') + ":"))
        self.tor_port_input = TextInput(text="9050", input_filter='int',
                                        multiline=False)
        box_port.add_widget(self.tor_port_input)
        btn_port = Button(text=I18N.short('apply', 'Apply'), size_hint_x=0.35)
        btn_port.bind(on_press=self.set_tor_port)
        box_port.add_widget(btn_port)
        inner.add_widget(box_port)

        # Gateway RNS (TCP) per la modalità Reticulum
        box_rns = BoxLayout(size_hint_y=None, height='40dp', spacing=4)
        box_rns.add_widget(Label(text=I18N.t("rns_gw")))
        self.rns_gw_input = TextInput(hint_text="192.168.1.10:4242",
                                      multiline=False)
        box_rns.add_widget(self.rns_gw_input)
        btn_rns = Button(text=I18N.t("save"), size_hint_x=0.35)
        btn_rns.bind(on_press=self.set_rns_gateway)
        box_rns.add_widget(btn_rns)
        inner.add_widget(box_rns)

        # Editor completo della config Reticulum (interfacce: RNode BLE, TCP, ...)
        btn_rns_cfg = Button(text=I18N.t("config_reticulum"),
                             size_hint_y=None, height='46dp')
        btn_rns_cfg.bind(on_press=self.open_rns_config)
        inner.add_widget(btn_rns_cfg)

        # Password
        btn_password = Button(text=I18N.short('change_password', 'Change Password'),
                              size_hint_y=None, height='46dp')
        btn_password.bind(on_press=self.change_password)
        inner.add_widget(btn_password)

        # Config
        btn_config = Button(text=I18N.t("config_gateway_sync"),
                            size_hint_y=None, height='46dp')
        btn_config.bind(on_press=self.open_config)
        inner.add_widget(btn_config)

        # Lingua
        inner.add_widget(Label(text=I18N.short('language', 'Language') + ":",
                               size_hint_y=None, height='22dp'))
        lang_row = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        for code in I18N.available():
            btn = Button(text=code.upper(), font_size='12sp')
            btn.bind(on_press=lambda _b, c=code: self.change_language(c))
            lang_row.add_widget(btn)
        inner.add_widget(lang_row)

        # Unità saldo (XRP/XLM vs drops/stroops)
        inner.add_widget(Label(text=I18N.t("unit") + ":", size_hint_y=None, height='22dp'))
        unit_row = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        _b1 = Button(text="XRP/XLM", font_size='11sp'); _b1.bind(on_press=lambda *_: self.set_unit("unit")); unit_row.add_widget(_b1)
        _b2 = Button(text="drops/stroops", font_size='11sp'); _b2.bind(on_press=lambda *_: self.set_unit("drops")); unit_row.add_widget(_b2)
        inner.add_widget(unit_row)

        # Valuta fiat (Nessuna/EUR/USD)
        inner.add_widget(Label(text=I18N.t("currency") + ":", size_hint_y=None, height='22dp'))
        cur_row = BoxLayout(size_hint_y=None, height='44dp', spacing=4)
        for _code, _lbl in (("none", I18N.t("none")), ("eur", "EUR"), ("usd", "USD")):
            _bc = Button(text=_lbl, font_size='12sp'); _bc.bind(on_press=lambda _b, c=_code: self.set_currency(c)); cur_row.add_widget(_bc)
        inner.add_widget(cur_row)

        inner.add_widget(Widget(size_hint_y=None, height='20dp'))
        scroll.add_widget(inner)
        layout.add_widget(scroll)

        self.status_label = Label(text="", size_hint_y=None, height='24dp',
                                  font_size='11sp')
        layout.add_widget(self.status_label)

        self.add_widget(layout)

    def on_pre_enter(self, *args):
        self.refresh_status()

    def refresh_status(self):
        backend = getattr(self.app, 'backend', None)
        if not backend:
            return
        self.internet_status.text = "ON" if backend.use_internet else "OFF"
        try:
            self.tor_status.text = "ON" if backend.use_tor else "OFF"
        except Exception:
            pass
        try:
            self.tor_port_input.text = str(backend.tor_socks_port)
        except Exception:
            pass

    def toggle_internet(self, instance):
        if self.app.backend:
            self.app.backend.set_use_internet(not self.app.backend.use_internet)
            self.refresh_status()

    def toggle_tor(self, instance):
        if self.app.backend:
            self.app.backend.set_use_tor(not self.app.backend.use_tor)
            self.refresh_status()


    def set_rns_gateway(self, instance):
        """Imposta il gateway RNS (IP:porta) usato in modalità Reticulum."""
        raw = self.rns_gw_input.text.strip()
        if not raw:
            self.status_label.text = I18N.t("insert_ip_port")
            return
        host, _, port = raw.partition(":")
        host = host.strip()
        try:
            port = int((port or "4242").strip())
        except ValueError:
            self.status_label.text = I18N.t("invalid_port")
            return
        if not host:
            self.status_label.text = I18N.t("invalid_ip")
            return
        try:
            ensure_rns_config(host, port)
        except Exception as exc:
            self.status_label.text = f"Errore config RNS: {str(exc)[:30]}"
            return
        prefs = load_prefs()
        prefs['rns_gateway'] = f"{host}:{port}"
        save_prefs(prefs)
        self.app._prefs = prefs
        self.status_label.text = f"RNS gw {host}:{port} — riavvia l'app"

    def open_rns_config(self, instance):
        """Editor della config Reticulum (``files/.reticulum/config``).

        Permette di aggiungere qualsiasi interfaccia: RNode via BLE
        (``port = ble://<MAC o nome>``), TCP client/server, UDP, ecc.
        """
        from kivy.uix.popup import Popup

        path = rns_config_path()
        try:
            text = path.read_text(encoding='utf-8')
        except Exception:
            ensure_rns_config()
            try:
                text = path.read_text(encoding='utf-8')
            except Exception:
                text = RNS_CONFIG_TEMPLATE.format(
                    tcp_block='\n' + _gateway_block(*DEFAULT_RNS_GATEWAY.split(':')))

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(Label(
            text="RNode BT/BLE:  port = ble://<MAC o nome>   |   "
                 "Gateway:  BackboneClientInterface (target_host/target_port)\n"
                 "[filter] required_only=yes + allowed_types=rns.rec.gateway, rns.rec.wallet "
                 "fa ricevere SOLO gli annunci PAX (scarta il flood)",
            font_size='9sp', size_hint_y=None, height='48dp'))

        editor = TextInput(text=text, font_size='9sp')
        content.add_widget(editor)

        btn_row = BoxLayout(size_hint_y=None, height='46dp', spacing=5)
        btn_save = Button(text=I18N.short('save_config', 'Save'))
        btn_reload = Button(text=I18N.short('reload_config', 'Reload'))
        btn_restart = Button(text=I18N.t("restart_app"))
        btn_close = Button(text=I18N.t("close"))
        for b in (btn_save, btn_reload, btn_restart, btn_close):
            btn_row.add_widget(b)
        content.add_widget(btn_row)

        popup = Popup(title=I18N.t("config_reticulum"), content=content,
                      size_hint=(0.97, 0.95))

        def do_save(*_a):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(editor.text, encoding='utf-8')
            except Exception as exc:
                self.status_label.text = f"Errore salvataggio: {str(exc)[:30]}"
                return
            self.status_label.text = I18N.t("config_rns_saved")

        def do_reload(*_a):
            try:
                editor.text = path.read_text(encoding='utf-8')
                self.status_label.text = I18N.t("config_loaded")
            except Exception as exc:
                self.status_label.text = f"{I18N.t('error')}: {str(exc)[:30]}"

        def do_restart(*_a):
            self.status_label.text = I18N.t("restarting")
            self.app.restart_app()

        btn_save.bind(on_press=do_save)
        btn_reload.bind(on_press=do_reload)
        btn_restart.bind(on_press=do_restart)
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def set_tor_port(self, instance):
        """Imposta la porta SOCKS di TOR."""
        if not self.app.backend:
            return
        try:
            port = int(self.tor_port_input.text.strip())
        except ValueError:
            self.status_label.text = I18N.t("invalid_port")
            return
        self.app.backend.tor_socks_port = port
        try:
            self.app.backend._update_proxy()
        except Exception as exc:
            print(f"[ui] tor proxy: {exc}")
        self.status_label.text = f"Porta TOR: {port}"

    def change_language(self, code):
        """Cambia lingua dell'interfaccia."""
        self.app.apply_language(code)
        self.status_label.text = f"Language: {code.upper()}"

    def set_unit(self, unit):
        prefs = load_prefs(); prefs["balance_unit"] = unit; save_prefs(prefs); self.app._prefs = prefs
        try:
            self.app.refresh_home()
        except Exception:
            pass
        self.status_label.text = I18N.t("config_saved")

    def set_currency(self, cur):
        prefs = load_prefs(); prefs["balance_currency"] = cur; save_prefs(prefs); self.app._prefs = prefs
        try:
            self.app.refresh_home()
        except Exception:
            pass
        self.status_label.text = I18N.t("config_saved")

    def open_config(self, instance):
        """Editor JSON della configurazione (gateway/wallet/sync)."""
        import json
        from kivy.uix.popup import Popup
        from paths import config_path

        path = config_path()
        try:
            text = path.read_text(encoding='utf-8')
        except Exception:
            text = "{}"

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        editor = TextInput(text=text, font_size='10sp')
        content.add_widget(editor)

        btn_row = BoxLayout(size_hint_y=None, height='46dp', spacing=5)
        btn_save = Button(text=I18N.short('save_config', 'Save'))
        btn_reload = Button(text=I18N.short('reload_config', 'Reload'))
        btn_close = Button(text=I18N.t("close"))
        btn_row.add_widget(btn_save)
        btn_row.add_widget(btn_reload)
        btn_row.add_widget(btn_close)
        content.add_widget(btn_row)

        popup = Popup(title=I18N.short('gateway_config', 'Config'), content=content,
                      size_hint=(0.95, 0.9))

        def do_save(*_a):
            try:
                json.loads(editor.text)
            except Exception as exc:
                self.status_label.text = f"JSON non valido: {str(exc)[:30]}"
                return
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(editor.text, encoding='utf-8')
                self.status_label.text = I18N.t("config_saved")
            except Exception as exc:
                self.status_label.text = f"Errore salvataggio: {str(exc)[:30]}"

        def do_reload(*_a):
            try:
                editor.text = path.read_text(encoding='utf-8')
                self.status_label.text = I18N.t("config_loaded")
            except Exception as exc:
                self.status_label.text = f"{I18N.t('error')}: {str(exc)[:30]}"

        btn_save.bind(on_press=do_save)
        btn_reload.bind(on_press=do_reload)
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def change_password(self, instance):
        """Popup per cambiare la password."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=10, padding=10)
        old_input = TextInput(password=True, hint_text=I18N.t("old_password"),
                              multiline=False, size_hint_y=None, height='44dp')
        new_input = TextInput(password=True, hint_text=I18N.t("new_password"),
                              multiline=False, size_hint_y=None, height='44dp')
        confirm_input = TextInput(password=True, hint_text=I18N.t("confirm_password"),
                                  multiline=False, size_hint_y=None, height='44dp')

        content.add_widget(Label(text=I18N.t("change_password"), size_hint_y=None, height='24dp'))
        content.add_widget(old_input)
        content.add_widget(new_input)
        content.add_widget(confirm_input)

        msg = Label(text="", size_hint_y=None, height='20dp', font_size='11sp',
                    color=(1, 0.4, 0.4, 1))
        content.add_widget(msg)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_change = Button(text=I18N.t("change"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_change)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)
        content.add_widget(Widget())

        popup = Popup(title=I18N.t("change_password"), content=content, size_hint=(0.95, 0.9))
        btn_cancel.bind(on_press=popup.dismiss)

        def do_change(*_a):
            old = old_input.text
            new = new_input.text
            confirm = confirm_input.text
            if new != confirm:
                msg.text = "Passwords don't match"
                return
            if len(new) < 4:
                msg.text = "Password too short (min 4)"
                return
            result = self.app.backend.change_password(old, new)
            if result.get("success"):
                popup.dismiss()
                self.app._password = new
                self.status_label.text = I18N.t("password_changed")
            else:
                msg.text = str(result.get("message", "Errore"))[:50]

        btn_change.bind(on_press=do_change)
        popup.open()


class SendTokenScreen(Screen):
    """Invia token (asset emessi) su XRP Ledger."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)

        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("send_token", "Invia Token"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)

        form = BoxLayout(orientation='vertical', spacing=8)
        self.address_input = TextInput(hint_text=I18N.t("address"), multiline=False,
                                       size_hint_y=None, height='44dp')
        form.add_widget(self.address_input)

        scan_row = BoxLayout(size_hint_y=None, height='40dp', spacing=4)
        scan_btn = Button(text=I18N.t("scan_qr"), font_size='12sp')
        scan_btn.bind(on_press=self.scan_qr)
        scan_row.add_widget(scan_btn)
        form.add_widget(scan_row)

        self.token_input = TextInput(hint_text=I18N.t("token_placeholder"), multiline=False,
                                     size_hint_y=None, height='44dp')
        self.amount_input = TextInput(hint_text=I18N.t("amount"), input_filter='float',
                                      multiline=False, size_hint_y=None, height='44dp')
        self.issuer_input = TextInput(hint_text=I18N.t("issuer_optional"), multiline=False,
                                      size_hint_y=None, height='44dp')
        self.dest_tag_input = TextInput(hint_text=I18N.t("dest_tag_optional"),
                                        input_filter='int', multiline=False,
                                        size_hint_y=None, height='44dp')
        form.add_widget(self.token_input)
        form.add_widget(self.amount_input)
        form.add_widget(self.issuer_input)
        form.add_widget(self.dest_tag_input)

        self.status_label = Label(text="", size_hint_y=None, height='40dp',
                                  font_size='13sp')
        form.add_widget(self.status_label)

        self.send_btn = Button(text=I18N.short("send_token", "Invia Token"), size_hint_y=None, height='48dp')
        self.send_btn.bind(on_press=self.send_token)
        form.add_widget(self.send_btn)
        form.add_widget(Widget())
        layout.add_widget(form)
        self.add_widget(layout)

    def scan_qr(self, *args):
        """Scansiona il QR del destinatario con la fotocamera."""
        open_qr_scanner(lambda code: setattr(self.address_input, 'text', code))

    def send_token(self, instance):
        address = self.address_input.text.strip()
        token = self.token_input.text.strip()
        if not address:
            self.status_label.text = I18N.t("address_required")
            return
        if not token:
            self.status_label.text = I18N.t("token_required")
            return
        try:
            amount = float(self.amount_input.text.strip())
            if amount <= 0:
                raise ValueError
        except ValueError:
            self.status_label.text = I18N.t("invalid_amount")
            return

        issuer = self.issuer_input.text.strip() or None
        destination_tag = None
        tag_text = self.dest_tag_input.text.strip()
        if tag_text:
            try:
                destination_tag = int(tag_text)
            except ValueError:
                self.status_label.text = I18N.t("invalid_dest_tag")
                return

        if self.app.backend is None:
            self.status_label.text = I18N.t("unlock_first")
            return

        self.send_btn.disabled = True
        self.status_label.text = I18N.t("sending")
        try:
            result = self.app.backend.send_token(address, token, amount,
                                                 issuer, destination_tag)
            if result.get("success"):
                self.status_label.text = (
                    f"Sent! Hash: {result.get('tx_hash', 'N/A')[:16]}...")
                self.address_input.text = ""
                self.token_input.text = ""
                self.amount_input.text = ""
                self.issuer_input.text = ""
                self.dest_tag_input.text = ""
            else:
                self.status_label.text = str(result.get("message", "Error"))[:60]
        except Exception as exc:
            self.status_label.text = str(exc)[:60]
        finally:
            self.send_btn.disabled = False


class TrustlineScreen(Screen):
    """Gestione trustline (lista + azioni)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self.trustlines = []

        layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        header = BoxLayout(size_hint_y=0.08)
        header.add_widget(Label(text=I18N.short("trustline", "Trustline"), font_size='20sp', bold=True))
        back_btn = Button(text=I18N.t("back"), size_hint_x=0.2)
        back_btn.bind(on_press=lambda x: setattr(self.app, 'current_screen', 'home'))
        header.add_widget(back_btn)
        layout.add_widget(header)

        self.status_label = Label(text="", size_hint_y=None, height='26dp',
                                  font_size='12sp')
        layout.add_widget(self.status_label)

        self.tl_scroll, self.tl_rows = make_scroll_list(0.6)
        layout.add_widget(self.tl_scroll)

        actions = BoxLayout(orientation='vertical', size_hint_y=0.24, spacing=5)
        row1 = BoxLayout(spacing=5)
        row2 = BoxLayout(spacing=5)
        btn_refresh = Button(text=I18N.short("refresh", "Aggiorna"), font_size='12sp')
        btn_refresh.bind(on_press=self.refresh_trustlines)
        btn_create = Button(text=I18N.t("create"), font_size='12sp')
        btn_create.bind(on_press=self.create_trustline)
        btn_flags = Button(text=I18N.t("issuer_flags"), font_size='12sp')
        btn_flags.bind(on_press=self.issuer_flags)
        btn_remove = Button(text=I18N.t("remove"), font_size='12sp')
        btn_remove.bind(on_press=self.remove_trustline)
        row1.add_widget(btn_refresh)
        row1.add_widget(btn_create)
        row2.add_widget(btn_flags)
        row2.add_widget(btn_remove)
        actions.add_widget(row1)
        actions.add_widget(row2)
        layout.add_widget(actions)

        self.add_widget(layout)

    def on_pre_enter(self, *args):
        self.refresh_trustlines()

    def refresh_trustlines(self, *args):
        if self.app.backend is None:
            self.status_label.text = I18N.t("unlock_first")
            return
        self.tl_rows.clear_widgets()
        self.tl_rows.add_widget(make_list_row(I18N.t("loading_trustlines")))
        def done(result):
            self.tl_rows.clear_widgets()
            if not result.get("success"):
                self.status_label.text = str(result.get("message", "Errore"))[:50]
                return
            self.trustlines = result.get("trustlines", []) or []
            self.status_label.text = f"{len(self.trustlines)} trustline"
            if not self.trustlines:
                self.tl_rows.add_widget(make_list_row(I18N.t("no_trustlines_found")))
                return
            for tl in self.trustlines:
                asset = tl.get("currency", tl.get("asset_code", "???"))
                issuer = tl.get("issuer", tl.get("asset_issuer", "N/A"))
                try:
                    bal = f"{float(tl.get('balance', 0)):.6f}".rstrip("0").rstrip(".")
                except (TypeError, ValueError):
                    bal = str(tl.get("balance", 0))
                try:
                    lim = f"{float(tl.get('limit', 0)):.6f}".rstrip("0").rstrip(".")
                except (TypeError, ValueError):
                    lim = str(tl.get("limit", 0))
                text = f"{asset}  {bal} / {lim}\n{issuer[:42]}"
                self.tl_rows.add_widget(make_list_row(
                    text, height=dp(56),
                    on_press=lambda _b, t=tl: self._open_actions(t)))
        run_async(self.app, I18N.short("trustline", "Trustline"), self.app.backend.get_trustlines, on_done=done,
                  status_label=self.status_label)


    def _open_actions(self, tl):
        """Popup con tutte le operazioni sulla trustline scelta."""
        from kivy.uix.popup import Popup
        from kivy.uix.gridlayout import GridLayout

        asset = tl.get("currency", tl.get("asset_code", ""))
        issuer = tl.get("issuer", tl.get("asset_issuer", ""))
        b = self.app.backend

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(Label(text=f"{asset}\n{issuer}", font_size='11sp',
                                 size_hint_y=None, height='52dp'))
        grid = GridLayout(cols=2, spacing=5, size_hint_y=None, height=dp(240))

        def add(label, fn):
            btn = Button(text=label, font_size='11sp')
            btn.bind(on_press=lambda *_: (popup.dismiss(), self._run_op(label, fn)))
            grid.add_widget(btn)

        add(I18N.t("request_info"), lambda: b.get_trustline_info(asset, issuer))
        add(I18N.t("authorize"), lambda: b.authorize_trustline(asset, issuer))
        add(I18N.t("unauthorize"), lambda: b.unauthorize_trustline(asset, issuer))
        add(I18N.t("no_ripple"), lambda: b.set_no_ripple(asset, issuer))
        add(I18N.t("ripple_ok"), lambda: b.clear_no_ripple(asset, issuer))
        add(I18N.t("limit"), lambda: self._modify_limit(asset, issuer, tl.get("limit", 0)))
        add(I18N.t("freeze"), lambda: b.freeze_trustline(asset, issuer))
        add(I18N.t("unfreeze"), lambda: b.unfreeze_trustline(asset, issuer))
        content.add_widget(grid)

        btn_close = Button(text=I18N.t("close"), size_hint_y=None, height='44dp')
        content.add_widget(btn_close)
        popup = Popup(title=f"Trustline {asset}", content=content,
                      size_hint=(0.95, 0.85))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def _run_op(self, label, fn):
        """Esegue un'operazione backend in background mostrando l'esito."""
        def done(result):
            if isinstance(result, dict):
                if result.get("success"):
                    extra = ""
                    if result.get("hash"):
                        extra = f" {str(result['hash'])[:10]}..."
                    self.status_label.text = f"{label}: OK{extra}"
                    try:
                        self.refresh_trustlines()
                    except Exception:
                        pass
                else:
                    self.status_label.text = f"{label}: {str(result.get('message', 'errore'))[:40]}"
            else:
                self.status_label.text = f"{label}: {str(result)[:40]}"
        run_async(self.app, label, fn, on_done=done,
                  status_label=self.status_label, guard=True)


    def create_trustline(self, instance):
        """Popup per creare una trustline."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        asset_input = TextInput(hint_text=I18N.t("asset"), multiline=False,
                                size_hint_y=None, height='44dp')
        issuer_input = TextInput(hint_text=I18N.t("issuer_address"), multiline=False,
                                 size_hint_y=None, height='44dp')
        limit_input = TextInput(text="1000000000", input_filter='float',
                                multiline=False, size_hint_y=None, height='44dp')
        content.add_widget(Label(text=I18N.t("create_trustline"), size_hint_y=None, height='24dp'))
        content.add_widget(asset_input)
        content.add_widget(issuer_input)
        content.add_widget(Label(text=I18N.t("limit"), size_hint_y=None, height='20dp'))
        content.add_widget(limit_input)

        msg = Label(text="", size_hint_y=None, height='20dp', font_size='11sp',
                    color=(1, 0.4, 0.4, 1))
        content.add_widget(msg)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_ok = Button(text=I18N.t("create"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_ok)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)
        content.add_widget(Widget())

        popup = Popup(title=I18N.t("create_trustline"), content=content, size_hint=(0.95, 0.8))
        btn_cancel.bind(on_press=popup.dismiss)

        def do_create(*_a):
            asset = asset_input.text.strip()
            issuer = issuer_input.text.strip()
            if not asset or not issuer:
                msg.text = "Asset e issuer obbligatori"
                return
            try:
                limit = float(limit_input.text.strip() or 0)
            except ValueError:
                msg.text = "Limite non valido"
                return
            popup.dismiss()
            self._run_op("Crea", lambda: self.app.backend.create_trustline(asset, issuer, limit))

        btn_ok.bind(on_press=do_create)
        popup.open()

    def remove_trustline(self, instance):
        """Sceglie una trustline e la rimuove."""
        from kivy.uix.popup import Popup

        if self.app.backend is None:
            return
        tls = self.trustlines or []
        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        scroll, rows = make_scroll_list(0.85)
        content.add_widget(scroll)
        btn_close = Button(text=I18N.t("close"), size_hint_y=None, height='44dp')
        content.add_widget(btn_close)

        popup = Popup(title=I18N.t("remove_trustline"), content=content, size_hint=(0.9, 0.85))
        btn_close.bind(on_press=popup.dismiss)

        def do_remove(asset, issuer):
            popup.dismiss()
            confirm_dialog(
                I18N.t("remove_trustline"),
                f"{I18N.t('remove')} {asset}?",
                lambda: self._run_op(
                    I18N.t("remove"),
                    lambda: self.app.backend.remove_trustline(asset, issuer)),
                I18N.t("remove"))

        for tl in tls:
            asset = tl.get("currency", tl.get("asset_code", "???"))
            issuer = tl.get("issuer", tl.get("asset_issuer", ""))
            rows.add_widget(make_list_row(
                f"{asset}  {issuer[:24]}",
                on_press=lambda _b, a=asset, i=issuer: do_remove(a, i)))
        if not tls:
            rows.add_widget(make_list_row(I18N.t("no_trustlines_found")))
        popup.open()


    def _modify_limit(self, asset, issuer, current):
        """Popup per cambiare il limite di una trustline."""
        from kivy.uix.popup import Popup

        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        limit_input = TextInput(text=str(current), input_filter='float',
                                multiline=False, size_hint_y=None, height='44dp')
        content.add_widget(Label(text=f"Nuovo limite per {asset}"))
        content.add_widget(limit_input)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_ok = Button(text=I18N.t("save"))
        btn_cancel = Button(text=I18N.t("cancel"))
        btn_box.add_widget(btn_ok)
        btn_box.add_widget(btn_cancel)
        content.add_widget(btn_box)

        popup = Popup(title=I18N.t("modify_limit"), content=content, size_hint=(0.9, 0.42))
        btn_cancel.bind(on_press=popup.dismiss)

        def do_save(*_a):
            try:
                new_limit = float(limit_input.text.strip())
            except ValueError:
                return
            popup.dismiss()
            self._run_op("Limite", lambda: self.app.backend.modify_trustline_limit(
                asset, issuer, new_limit))

        btn_ok.bind(on_press=do_save)
        popup.open()

    def issuer_flags(self, instance):
        """Mostra e modifica i flag dell'issuer."""
        from kivy.uix.popup import Popup

        if self.app.backend is None:
            return
        result = self.app.backend.get_issuer_flags()
        if isinstance(result, dict) and result.get("success"):
            flags = result.get("flags", {}) or {}
            text = "\n".join(f"{k}: {'ON' if v else 'OFF'}" for k, v in flags.items())
        elif isinstance(result, dict):
            text = str(result.get("message", "Flags non disponibili"))
        else:
            text = str(result)

        content = BoxLayout(orientation='vertical', spacing=6, padding=8)
        content.add_widget(Label(text=text or I18N.t("no_flags"), font_size='11sp',
                                 size_hint_y=None, height='110dp'))
        flag_input = TextInput(hint_text=I18N.t("flag"), multiline=False,
                               size_hint_y=None, height='44dp')
        content.add_widget(flag_input)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_on = Button(text=I18N.t("activate"))
        btn_off = Button(text=I18N.t("deactivate"))
        btn_close = Button(text=I18N.t("close"))
        btn_box.add_widget(btn_on)
        btn_box.add_widget(btn_off)
        btn_box.add_widget(btn_close)
        content.add_widget(btn_box)

        popup = Popup(title=I18N.t("issuer_flags"), content=content, size_hint=(0.95, 0.7))
        btn_close.bind(on_press=popup.dismiss)

        def set_flag(enable):
            name = flag_input.text.strip()
            if not name:
                return
            popup.dismiss()
            self._run_op(f"Flag {name}",
                         lambda: self.app.backend.set_issuer_flag(name, enable))

        btn_on.bind(on_press=lambda *_: set_flag(True))
        btn_off.bind(on_press=lambda *_: set_flag(False))
        popup.open()


class PaxWalletApp(App):
    """Applicazione Android PAX Wallet"""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.backend = None
        self._password = None
        self._current_screen = 'home'
        self._prefs = load_prefs()
        I18N.set_language(self._prefs.get('language', 'en'))

    @property
    def current_screen(self):
        return self._current_screen

    @current_screen.setter
    def current_screen(self, value):
        """Cambia schermata e allinea lo ScreenManager."""
        self._current_screen = value
        sm = getattr(self, 'sm', None)
        if sm is not None and value in sm.screen_names:
            sm.current = value
    
    def _build_screens(self):
        self.home_screen = HomeScreen(name='home')
        self.wallet_screen = WalletScreen(name='wallet')
        self.send_screen = SendScreen(name='send')
        self.history_screen = HistoryScreen(name='history')
        self.reticulum_screen = ReticulumScreen(name='reticulum')
        self.address_book_screen = AddressBookScreen(name='address_book')
        self.settings_screen = SettingsScreen(name='settings')
        self.send_token_screen = SendTokenScreen(name='send_token')
        self.trustline_screen = TrustlineScreen(name='trustline')
        self.sm.add_widget(self.home_screen)
        self.sm.add_widget(self.wallet_screen)
        self.sm.add_widget(self.send_screen)
        self.sm.add_widget(self.history_screen)
        self.sm.add_widget(self.reticulum_screen)
        self.sm.add_widget(self.address_book_screen)
        self.sm.add_widget(self.settings_screen)
        self.sm.add_widget(self.send_token_screen)
        self.sm.add_widget(self.trustline_screen)

    def build(self):
        self.sm = ScreenManager()
        self._build_screens()
        Clock.schedule_once(self.unlock, 0.5)
        # Nessun polling automatico: su Reticulum le richieste sono SOLO manuali
        # (pulsante "R" -> refresh_home). Evita di saturare il gateway.
        return self.sm
    
    def on_start(self):
        """Registra il tasto BACK e verifica le librerie QR."""
        # self-test QR/pyzbar (una riga nei log all'avvio)
        try:
            import io as _io
            import qrcode as _qrcode
            from PIL import Image as _PILImage
            from pyzbar.pyzbar import decode as _decode
            _buf = _io.BytesIO()
            _qrcode.make("pax-selftest").save(_buf)
            _buf.seek(0)
            _res = _decode(_PILImage.open(_buf).convert("L"))
            _payload = _res[0].data.decode() if _res else None
            print(f"[qr] self-test OK: {len(_res)} codici, payload={_payload}")
        except Exception as _exc:
            print(f"[qr] self-test FALLITO: {_exc}")

        # Abilita la ricezione multicast WiFi (AutoInterface su Android)
        try:
            from jnius import autoclass
            from android import mActivity
            _ctx = autoclass('android.content.Context')
            _wm = mActivity.getSystemService(_ctx.WIFI_SERVICE)
            _lock = _wm.createMulticastLock('paxwallet_mcast')
            _lock.setReferenceCounted(False)
            _lock.acquire()
            self._mcast_lock = _lock
            print("[app] WifiMulticastLock acquisito")
        except Exception as _exc:
            print(f"[app] multicast lock non disponibile: {_exc}")

        try:
            Window.bind(on_keyboard=self._on_keyboard)
        except Exception as exc:  # pragma: no cover - difensivo
            print(f"[ui] impossibile agganciare il tasto back: {exc}")

    def apply_language(self, lang):
        """Cambia lingua, la salva e ricostruisce la UI."""
        if not lang or lang == I18N.language:
            return
        I18N.set_language(lang)
        prefs = load_prefs()
        prefs['language'] = lang
        save_prefs(prefs)
        self._prefs = prefs
        self._rebuild_ui()

    def _rebuild_ui(self):
        """Ricrea le schermate (usato al cambio lingua)."""
        try:
            self.sm.clear_widgets()
        except Exception as exc:
            print(f"[ui] rebuild: {exc}")
        self._build_screens()
        if self.backend:
            try:
                active = self.backend.get_active_wallet()
                self.home_screen.update_address(active.get("address", ""))
            except Exception as exc:
                print(f"[ui] rebuild stato: {exc}")
            def _bal(result):
                if result.get("success"):
                    self.home_screen.update_balance(
                        result.get("balance", 0), result.get("crypto", "XRP"), result.get("rates"))
            run_async(self, I18N.t("balance"), self.backend.get_balance, on_done=_bal)
        self.current_screen = 'home'

    def refresh_home(self, *args):
        """Aggiorna saldo e indirizzo (in background)."""
        if not self.backend:
            return
        def done(result):
            try:
                if result.get("success"):
                    self.home_screen.update_balance(
                        result.get("balance", 0), result.get("crypto", "XRP"), result.get("rates"))
                address = self.backend.get_address()
                if address.get("success"):
                    self.home_screen.update_address(address.get("address", ""))
            except Exception as exc:
                print(f"[ui] refresh: {exc}")
        run_async(self, I18N.t("balance"), self.backend.get_balance, on_done=done)

    def _on_keyboard(self, _window, key, *args):
        """BACK: torna a Home invece di chiudere l'app (dalla Home chiude)."""
        if key != 27:  # 27 = ESC / BACK su Android
            return False
        # se c'e' un popup aperto lascia che si chiuda da solo
        for child in list(Window.children):
            if child.__class__.__name__ == 'ModalView':
                return False
        current = getattr(self, 'current_screen', 'home')
        if current and current != 'home':
            self.current_screen = 'home'
            return True
        return False

    def unlock(self, dt):
        self._apply_rns_gateway()
        from kivy.uix.popup import Popup
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.textinput import TextInput
        
        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        password_input = TextInput(password=True, hint_text=I18N.t("insert_password"),
                                   multiline=False, size_hint_y=None, height='44dp')
        content.add_widget(Label(text="PAX WALLET", size_hint_y=None, height='28dp'))
        content.add_widget(password_input)

        btn_box = BoxLayout(size_hint_y=None, height='48dp', spacing=5)
        btn_unlock = Button(text=I18N.t("unlock"))
        btn_box.add_widget(btn_unlock)
        content.add_widget(btn_box)
        
        popup = Popup(title=I18N.t("unlock"), content=content, size_hint=(0.9, 0.45))
        
        def do_unlock(instance):
            password = password_input.text
            if not password:
                return
            self.backend = create_backend(password)
            self.backend.init()
            active = self.backend.get_active_wallet()
            if active.get("name") and active.get("loaded"):
                self._password = password
                popup.dismiss()
                address = active.get("address", "")
                self.home_screen.update_address(address)
                def _bal(result):
                    if result.get("success"):
                        self.home_screen.update_balance(result.get("balance", 0), result.get("crypto", "XRP"), result.get("rates"))
                run_async(self, I18N.t("balance"), self.backend.get_balance, on_done=_bal)
            else:
                try:
                    wallets = self.backend.list_wallets() or []
                except Exception:
                    wallets = []
                if not wallets:
                    # primo avvio: nessun wallet presente -> si entra per crearlo
                    self._password = password
                    popup.dismiss()
                else:
                    content.add_widget(Label(text=I18N.t("incorrect_password"), color=(1, 0, 0, 1)))
        
        btn_unlock.bind(on_press=do_unlock)
        password_input.bind(on_text_validate=do_unlock)
        popup.open()
    
    def _apply_rns_gateway(self):
        """Scrive la config RNS (con gateway TCP se configurato)."""
        try:
            gateway = (self._prefs or {}).get('rns_gateway', '').strip()
            if not gateway:
                gateway = DEFAULT_RNS_GATEWAY
            host, _, port = gateway.partition(":")
            ensure_rns_config(host.strip(), int((port or "4242").strip()))
        except Exception as exc:
            print(f"[rns] applicazione config: {exc}")

    def restart_app(self):
        """Riavvia l'app Android (applica la nuova config Reticulum).

        Il restart in-process di RNS non e' affidabile (il singleton RNS e
        ``Transport.exit_handler`` possono bloccarsi), quindi si riavvia il
        processo dell'app: config, wallet e identita' restano su disco.
        """
        try:
            from jnius import autoclass
            from android import mActivity

            Intent = autoclass('android.content.Intent')
            pm = mActivity.getPackageManager()
            intent = pm.getLaunchIntentForPackage(mActivity.getPackageName())
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                            | Intent.FLAG_ACTIVITY_CLEAR_TASK)
            mActivity.startActivity(intent)
            print("[app] riavvio richiesto")
        except Exception as exc:
            print(f"[app] restart: {exc}")
            return False, f"Riavvio non disponibile: {str(exc)[:30]}"
        import os
        os._exit(0)
        return True, "Riavvio app…"

    def update_status(self, dt):
        if not self.backend:
            return
        self.refresh_home()


def main():
    PaxWalletApp().run()


if __name__ == "__main__":
    main()