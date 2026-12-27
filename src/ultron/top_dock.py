# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Small native top-edge launcher. No browser, audio capture or animation atlas."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import math
import queue
import threading
import time

from ultron.robot_face import RobotFace, RobotMotion

log = logging.getLogger(__name__)


def dock_rect(area, scale: float, expanded: bool, anchor: float = .5):
    """Clamp to one monitor's working area, including negative monitor origins."""
    left, top, right, bottom = area
    scale = max(.75, min(3., scale))
    width = min(right - left, round((484 if expanded else 70) * scale))
    height = min(bottom - top, round((68 if expanded else 44) * scale))
    anchor = float(anchor) if isinstance(anchor, (int, float)) and math.isfinite(anchor) else .5
    center = left + (right - left) * max(0., min(1., anchor))
    x = max(left, min(right - width, round(center - width / 2)))
    return x, top, width, height


def dock_gesture(dx: int, dy: int, expanded: bool, threshold: int = 10):
    if abs(dx) < threshold and abs(dy) < threshold:
        return 'click'
    if abs(dx) > abs(dy):
        return 'move'
    return 'expand' if dy > 0 else 'collapse'


def dock_status(state: str, listening: bool):
    if not listening:
        return 'Microfone pausado', '#91a7b7'
    return {
        'idle': ('À sua disposição, senhor', '#9bb7c7'),
        'follow': ('Aguardando sua próxima frase', '#41dcff'),
        'hearing': ('Ouvindo o senhor…', '#41dcff'),
        'thinking': ('Preparando a resposta…', '#7caeff'),
        'speaking': ('Falando com o senhor', '#41dcff'),
        'starting': ('Iniciando os serviços…', '#91a7b7'),
        'paused': ('Microfone pausado', '#91a7b7'),
        'error': ('Verifique o microfone no menu', '#f2b96c'),
        'failed': ('Abra o Jarvis para verificar', '#f2b96c'),
    }.get(state, ('À sua disposição, senhor', '#9bb7c7'))


class TopDock:
    KEY = '#010203'
    BG = '#09131d'
    PANEL = '#102330'
    CYAN = '#42dcff'

    def __init__(self, app, *, actions, save, hud_visible):
        import tkinter as tk
        self.app, self.actions = app, actions
        self.save, self.hud_visible = save, hud_visible
        self.tk = tk
        self.scale = ctypes.windll.user32.GetDpiForSystem() / 96
        self.SIZE = round(96 * self.scale)  # pilot status pill's existing scale
        self.root = tk.Tk()
        self.root.withdraw()
        self.win = tk.Toplevel(self.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.configure(bg=self.KEY)
        self.win.attributes('-topmost', True, '-transparentcolor', self.KEY)
        self.canvas = tk.Canvas(self.win, bg=self.KEY, bd=0, highlightthickness=0, takefocus=True)
        self.canvas.pack(fill='both', expand=True)
        anchor = app.s.get('dock_anchor', .5)
        self.anchor = anchor if isinstance(anchor, (int, float)) and math.isfinite(anchor) else .5
        saved_area = app.s.get('dock_monitor')
        point = ((saved_area[0]+saved_area[2])//2,(saved_area[1]+saved_area[3])//2) if isinstance(saved_area,list) and len(saved_area)==4 and all(type(v) is int for v in saved_area) else None
        self.area = self._monitor(point)
        self.expanded = False
        self.pinned = False
        self.shown = None
        self.press = None
        self.tick = 0
        self.hover = False
        self.animation = 0
        self.animating = False
        self.hide_job = None
        self.notice = ''
        self.notice_until = 0.
        self.results = queue.Queue()
        self.pending = set()
        self.buttons = []
        self.last_view = None
        self.draft = tk.StringVar(master=self.root)
        self.entry = None
        self.more = False
        self.reply = ''
        self.reply_height = 105
        self.history = []
        self.request_id = 0
        self.answers = queue.Queue()
        self.draft.trace_add('write', self._draft_changed)
        self.robot_motion=RobotMotion()
        self.robot=None
        self.gaze=(0.,0.)
        self.frame_job=None
        self._hud_visible = False
        self._next_hud_check = 0.
        self._pill_init(tk, self.root.winfo_screenwidth())
        self.menu = tk.Menu(self.win, tearoff=False)
        self.menu.add_command(label='Abrir Jarvis', command=lambda: self._action('open'))
        self.menu.add_command(label='Recolher painel', command=lambda: self._expand(False))
        self.robot_motion_var=tk.BooleanVar(master=self.root,value=self.app.s.get('dock_animations',True))
        self.menu.add_checkbutton(label='Animações do robô',variable=self.robot_motion_var,command=self._toggle_robot_motion)
        self.menu.add_separator()
        self.menu.add_command(label='Ocultar aba do topo', command=lambda: self._action('hide'))
        self.menu.add_command(label='Sair do Jarvis', command=lambda: self._action('quit'))
        self.canvas.bind('<ButtonPress-1>', self._down)
        self.canvas.bind('<B1-Motion>', self._drag)
        self.canvas.bind('<ButtonRelease-1>', self._up)
        self.canvas.bind('<Button-3>', lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.win.bind('<Escape>', self._escape)
        self.win.bind('<Control-period>', lambda e: self._options())
        self.win.bind('<Leave>', self._leave)
        self.win.bind('<Enter>', self._enter)
        self.win.bind('<Motion>',self._look)
        self._geometry(False)
        self._draw()
        self._frame()

    def _monitor(self, point=None):
        class MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        user = ctypes.windll.user32
        user.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user.MonitorFromPoint.restype = wintypes.HANDLE
        user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
        origin = point or (self.root.winfo_screenwidth() // 2, 0)
        handle = user.MonitorFromPoint(wintypes.POINT(*origin), 2)
        info = MONITORINFO(); info.cbSize = ctypes.sizeof(info)
        if user.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _geometry(self, expanded, height=None):
        x, y, width, target_height = dock_rect(self.area, self.scale, expanded, self.anchor)
        if expanded:
            extra = 242 if self.more else (self.reply_height if self.reply else 0)
            target_height = min(self.area[3]-self.area[1],target_height+round(extra*self.scale))
        height = target_height if height is None else height
        # Tk interprets negative offsets as distances from right/bottom. wm geometry
        # uses +negative for literal virtual-desktop coordinates.
        self.win.geometry(f'{width}x{height}+{x}+{y}')
        if hasattr(self, 'pill'):
            px = x + width // 2 - getattr(self, 'pill_width', round(440 * self.scale)) // 2
            self.pill.geometry(f'+{px}+{y + height + round(8*self.scale)}')

    def _round(self, box, radius, fill, outline=''):
        x1,y1,x2,y2 = box
        r = min(radius,(y2-y1)/2,(x2-x1)/2)
        points = []
        for i,(cx,cy) in enumerate(((x2-r,y1+r),(x2-r,y2-r),(x1+r,y2-r),(x1+r,y1+r))):
            for step in range(17):
                angle = ((i-1)+step/16)*math.pi/2
                points.extend((cx+math.cos(angle)*r,cy+math.sin(angle)*r))
        return self.canvas.create_polygon(points,fill=fill,outline=outline,width=1)

    def _icon(self, key):
        from PIL import Image, ImageDraw, ImageTk
        cache = getattr(self, '_icon_cache', None)
        if cache is None:self._icon_cache = cache = {}
        if key in cache:return cache[key]
        size = max(14, round(17*self.scale)); ss = 4
        image = Image.new('RGBA',(size*ss,size*ss))
        draw = ImageDraw.Draw(image); unit = size*ss/16
        color = '#072334' if key=='send' else '#a9c3d4' if key in ('close','more','muted') else '#62d9f4'; width = max(1,round(unit*1.25))
        def line(points):draw.line([(round(x*unit),round(y*unit)) for x,y in points],fill=color,width=width,joint='curve')
        if key=='open':
            line([(9,2),(14,2),(14,7)]);line([(14,2),(7,9)]);line([(6,3),(2,3),(2,14),(13,14),(13,10)])
        elif key=='send':
            line([(3,8),(8,3),(13,8)])
            line([(8,3),(8,14)])
        elif key=='more':
            for x in (3,8,13):
                draw.ellipse(((x-1.25)*unit,6.75*unit,(x+1.25)*unit,9.25*unit),fill=color)
        elif key=='close':
            line([(4,4),(12,12)])
            line([(12,4),(4,12)])
        elif key=='pin':
            line([(6,2),(14,10),(10,10),(7,13),(3,9),(6,6),(6,2)])
            line([(5,11),(2,14)])
        elif key=='brief':
            draw.rectangle(tuple(round(v*unit) for v in (2,4,14,14)),outline=color,width=width)
            line([(2,7),(14,7)]);line([(5,1),(5,5)]);line([(11,1),(11,5)]);line([(5,10),(10,10)])
        elif key in ('mic','muted'):
            draw.rounded_rectangle(tuple(round(v*unit) for v in (6,1,10,10)),radius=2*unit,outline=color,width=width)
            line([(3,7),(3,9),(5,12),(11,12),(13,9),(13,7)]);line([(8,12),(8,15)])
            if key=='muted':
                line([(1,1),(15,15)])
        elif key=='music':
            draw.rectangle(tuple(round(v*unit) for v in (3,3,13,13)),outline=color,width=width)
        elif key=='cancel':
            draw.ellipse(tuple(round(v*unit) for v in (1,1,15,15)),outline=color,width=width)
            line([(5,5),(11,11)]);line([(5,11),(11,5)])
        elif key=='hide':
            line([(2,2),(14,2)]);line([(4,9),(8,5),(12,9)]);line([(8,5),(8,14)])
        cache[key]=ImageTk.PhotoImage(image.resize((size,size),Image.Resampling.LANCZOS),master=self.root)
        return cache[key]

    def _button(self, label, key, x, y, callback, width=34, height=34, row=False):
        k = self.scale
        bg = self.PANEL if row else self.BG
        button = self.tk.Button(
            self.canvas, text=label, image=self._icon(key), command=callback,
            compound='left' if row else 'none', anchor='w' if row else 'center',
            padx=10 if row else 0, pady=0, bg=bg, fg='#ddedf7',
            activebackground='#183447', activeforeground='#ffffff',
            relief='flat', bd=0, cursor='hand2', font=('Segoe UI',-round(13*k)),
            highlightthickness=0, takefocus=True)
        button.bind('<Enter>', lambda _: button.configure(bg='#183447'))
        button.bind('<Leave>', lambda _: button.configure(bg=bg))
        button.bind('<FocusIn>', lambda _: button.configure(bg='#183447'))
        button.bind('<FocusOut>', lambda _: button.configure(bg=bg))
        button.bind('<Return>', lambda _: button.invoke())
        item = self.canvas.create_window(round(x*k),round(y*k),anchor='nw',window=button,
                                         width=round(width*k),height=round(height*k))
        button.item = item
        self.buttons.append(button)
        return button

    def _draw(self):
        for button in self.buttons:
            button.destroy()
        self.buttons.clear()
        if self.entry is not None:
            self.entry.destroy()
            self.entry = None
            self.hint.destroy()
        self._clear_extra()
        self.canvas.delete('all')
        self.robot = None
        k = self.scale
        if not self.expanded:
            self.more = False
            self.robot=RobotFace(self.canvas,3*k,0,64*k,40*k)
            self.canvas.create_line(31*k,40*k,35*k,43*k,39*k,40*k,fill='#6deaff',
                                    width=max(1,k),smooth=True,tags='pull',
                                    state='normal' if self.hover else 'hidden')
            self.canvas.configure(cursor='hand2')
            return
        self.canvas.configure(cursor='arrow')
        w = self._width()
        self.shell = self._round((1,6*k,round(w*k)-1,64*k),29*k,self.BG,'#2a5066')
        self.robot = RobotFace(self.canvas,12*k,13*k,52*k,42*k)
        self.canvas.create_line(74*k,24*k,74*k,46*k,fill='#224055')
        self.entry = self.tk.Entry(self.canvas, textvariable=self.draft, bg=self.BG, fg='#eaf8ff',
            selectbackground='#1a5d76',selectforeground='white',insertbackground=self.CYAN,
            font=('Segoe UI',-round(15*k)),bd=0,highlightthickness=0,relief='flat')
        self.entry_slot = self.canvas.create_window(88*k,35*k,anchor='w',window=self.entry,
                                                   height=round(32*k))
        self.hint = self.tk.Label(self.canvas,fg='#91afc2',bg=self.BG,padx=0,anchor='w',
                                  font=('Segoe UI',-round(15*k)),cursor='xterm')
        self.hint_slot = self.canvas.create_window(90*k,35*k,anchor='w',window=self.hint,
                                                  height=round(30*k))
        self.hint.bind('<Button-1>',lambda _:self._focus_entry())
        self.entry.bind('<Return>',self._submit)
        self.entry.bind('<KP_Enter>',self._submit)
        self.entry.bind('<FocusIn>',lambda _:self.canvas.itemconfigure(self.shell,outline='#3986a7') if self.expanded else None)
        self.entry.bind('<FocusOut>',lambda _:self.canvas.itemconfigure(self.shell,outline='#2a5066') if self.expanded else None)
        self.entry.bind('<Button-3>',self._edit_menu)
        self.mic_button = self._button('Pausar microfone','mic',w-86,18,lambda:self._action('mic'))
        self.more_button = self._button('Mais opções','more',w-49,18,self._options)
        self.send_circle = self.canvas.create_oval((w-127)*k,17*k,(w-91)*k,53*k,fill=self.CYAN,outline='')
        self.send_button = self._button('Enviar','send',w-121,23,self._submit,24,24)
        self.send_button.configure(bg=self.CYAN,activebackground=self.CYAN)
        self.canvas.tag_bind(self.send_circle,'<ButtonPress-1>', self._send_edge)
        self.canvas.tag_bind(self.send_circle,'<Enter>',lambda _:self.canvas.configure(cursor='hand2'))
        self.canvas.tag_bind(self.send_circle,'<Leave>',lambda _:self.canvas.configure(cursor='arrow'))
        for event in ('<Enter>','<Leave>','<FocusIn>','<FocusOut>'):
            self.send_button.unbind(event)
        self.send_button.bind('<FocusIn>',lambda _: self.canvas.itemconfigure(self.send_circle,outline='white',width=2))
        self.send_button.bind('<FocusOut>',lambda _: self.canvas.itemconfigure(self.send_circle,outline=''))
        self._refresh_status()
        self._extra()

    def _width(self):
        return dock_rect(self.area,self.scale,True,self.anchor)[2]/self.scale

    def _send_edge(self,_):
        self.press = None
        self.send_button.after_idle(self.send_button.invoke)
        return 'break'

    def _edit_menu(self,event):
        menu = self.tk.Menu(self.entry,tearoff=False)
        for name,action in [('Recortar','Cut'),('Copiar','Copy'),('Colar','Paste'),('Selecionar tudo','SelectAll')]:
            menu.add_command(label=name,command=lambda a=action:self.entry.event_generate('<<'+a+'>>'))
        menu.tk_popup(event.x_root,event.y_root)

    def _focus_entry(self):
        if self.entry is not None and self.win.winfo_viewable():
            self.entry.focus_force()
            self.entry.icursor('end')
            self.entry.xview_moveto(1)

    def _draft_changed(self,*_):
        if self.entry is None or not self.expanded:
            return
        sending = 'ask' in self.pending
        typed = bool(self.draft.get().strip())
        k = self.scale
        width = max(26,round((self._width()-(222 if typed or sending else 184))*k))
        self.canvas.itemconfigure(self.entry_slot,width=width)
        self.canvas.itemconfigure(self.hint_slot,width=width,state='hidden' if self.draft.get() else 'normal')
        for item in (self.send_circle,self.send_button.item):
            self.canvas.itemconfigure(item,state='normal' if typed or sending else 'hidden')

    def _clear_extra(self):
        for widget in getattr(self,'extra_widgets',[]):
            widget.destroy()
            if widget in self.buttons:
                self.buttons.remove(widget)
        self.extra_widgets = []
        self.canvas.delete('extra')

    def _extra(self):
        self._clear_extra()
        if not self.expanded:
            return
        k, w = self.scale, self._width()
        def box(x,y,r,b):
            item = self._round((x*k,y*k,r*k,b*k),16*k,self.PANEL,'#294455')
            self.canvas.addtag_withtag('extra',item)
        if self.more:
            box(w-240,70,w-5,307)
            items = [
                ('open','Abrir Jarvis'),('brief','Resumo do dia'),('music','Parar música'),
                ('cancel','Cancelar atividade'),('pin','Soltar barra' if self.pinned else 'Fixar barra'),
                ('hide','Ocultar aba')]
            for i,(key,label) in enumerate(items):
                button = self._button('   '+label,key,w-230,78+37*i,
                                      lambda action=key:self._choose(action),215,36,True)
                self.canvas.addtag_withtag('extra',button.item)
                self.extra_widgets.append(button)
                if key in self.pending:
                    button.configure(state='disabled')
                button.bind('<Down>',lambda _,j=i:self.extra_widgets[(j+1)%6].focus_set())
                button.bind('<Up>',lambda _,j=i:self.extra_widgets[(j-1)%6].focus_set())
        elif self.reply:
            import tkinter.font as tkfont
            font = tkfont.Font(root=self.canvas,family='Segoe UI',size=-round(13*k))
            width = max(20,round((w-75)*k))
            lines = 0
            for line in self.reply.splitlines():
                # Short answers only need a single line. Limit measurement
                # even when the model returns a long document.
                lines += max(1,math.ceil(font.measure(line[:380])/width))
                if len(line)>380 or lines>=4:
                    lines=4
                    break
            self.reply_height = max(52,min(4,lines)*(font.metrics('linespace')/k+2)+33)
            box(6,70,w-6,64+self.reply_height)
            text = self.tk.Text(self.canvas,wrap='word',font=('Segoe UI',-round(13*k)),
                                fg='#def2ff',bg=self.PANEL,selectbackground='#1a5d76',
                                relief='flat',bd=0,highlightthickness=0,spacing2=2)
            text.insert('1.0',self.reply)
            text.configure(state='disabled')
            text.bind('<Tab>',lambda _:self._return_to_input())
            self.canvas.create_window(22*k,83*k,anchor='nw',window=text,tags='extra',
                                      width=width,height=round((self.reply_height-28)*k))
            close = self._button('Fechar resposta','close',w-44,78,self._dismiss,28,28,True)
            close.configure(compound='none',anchor='center',padx=0)
            self.canvas.addtag_withtag('extra',close.item)
            self.extra_widgets.extend([text,close])
        if not self.animating:
            self._geometry(True)

    def _return_to_input(self):
        self._focus_entry()
        return 'break'

    def _dismiss(self):
        self.reply = ''
        self._extra()
        self._focus_entry()

    def _options(self):
        if not self.expanded or self.animating:
            return
        self.more = not self.more
        self._extra()
        if self.more:
            self.extra_widgets[0].focus_set()
        else:
            self._focus_entry()

    def _choose(self,key):
        self.more = False
        self._extra()
        if key=='pin':
            self._pin()
        else:
            self._action(key)

    def _escape(self,_=None):
        if self.more:
            self._options()
        elif self.reply:
            self._dismiss()
        else:
            self._expand(False)
        return 'break'

    def _submit(self,_=None):
        if 'ask' in self.pending:
            return 'break'
        prompt = self.draft.get().strip()
        if not prompt or 'ask' not in self.actions:
            return 'break'
        self.more = False
        self.reply = ''
        self._extra()
        self.request_id += 1
        token = self.request_id
        self.pending.add('ask')
        self.draft.set('')
        self._refresh_status()
        messages = self.history[-10:] + [{'role':'user','content':prompt}]
        def run():
            try:
                result = self.actions['ask'](messages).strip()
            except Exception as exc:
                log.warning('Quick bar request failed (%s)',type(exc).__name__)
                result = ''
            self.answers.put((token,messages,result))
        threading.Thread(target=run,daemon=True,name='jarvis-quick-bar').start()
        return 'break'

    def _receive(self):
        while not self.answers.empty():
            token,messages,result = self.answers.get_nowait()
            if token != self.request_id:
                continue
            self.pending.discard('ask')
            if result:
                self.history = messages+[{'role':'assistant','content':result}]
                self.reply = result
            else:
                self.reply = 'Não recebi a resposta. Confira antes de tentar novamente.'
                if not self.draft.get():
                    self.draft.set(messages[-1]['content'])
            if self.expanded and not self.more:
                self._extra()
            self._refresh_status()


    def _expand(self, expanded, animate=True):
        if self.expanded == expanded:
            return
        self._cancel_hide()
        start_height = self.win.winfo_height()
        self.expanded = expanded
        self.animation += 1
        generation = self.animation
        self.animating = animate and self.app.s.get('dock_animations', True)
        if not self.animating:
            self._geometry(expanded)
            self._draw()
            if expanded and animate:
                self._focus_entry()
            return
        # Reveal the actual controls by clipping the panel once. Keep the canvas,
        # head and focus targets intact throughout the slide.
        if expanded:
            self._geometry(True, start_height)
            self._draw()
        target = dock_rect(self.area,self.scale,expanded,self.anchor)[3]
        started = time.monotonic()
        def step():
            if generation != self.animation or self.app.done:
                return
            t = min(1., (time.monotonic() - started) / .165)
            progress = 1 - (1-t)**3
            if t < 1:
                self._geometry(True, round(start_height+(target-start_height)*progress))
                self.root.after(15, step)
            else:
                self.animating = False
                self._geometry(expanded)
                if expanded:
                    self._refresh_status()
                    self._focus_entry()
                else:
                    self._draw()
        step()

    def _pin(self):
        self.pinned = not self.pinned
        self._cancel_hide()
        self._refresh_status()
        if self.expanded:
            self._focus_entry()

    def _cancel_hide(self):
        if self.hide_job is not None:self.root.after_cancel(self.hide_job);self.hide_job=None

    def _enter(self, _event=None):
        self._cancel_hide()
        if self.frame_job is not None:
            self.root.after_cancel(self.frame_job)
            self.frame_job=self.root.after(0,self._frame)
        if not self.hover:
            self.hover=True
            if not self.expanded:self.canvas.itemconfigure("pull",state="normal")

    def _leave(self, _event=None):
        self.hover=False
        self.gaze=(0.,0.)
        if not self.expanded:self.canvas.itemconfigure("pull",state="hidden");return
        self._cancel_hide()
        def hide():
            self.hide_job=None
            x,y=self.win.winfo_pointerxy()
            inside=self.win.winfo_x()<=x<self.win.winfo_x()+self.win.winfo_width() and self.win.winfo_y()<=y<self.win.winfo_y()+self.win.winfo_height()
            if not inside and not self.pinned and not self.draft.get() and 'ask' not in self.pending and not self.reply:
                self._expand(False)
        self.hide_job=self.root.after(1000,hide)

    def _toggle_robot_motion(self):
        self.app.s['dock_animations']=bool(self.robot_motion_var.get())
        self.save(self.app.s)

    def _look(self,event):
        if not self.robot:return
        cx=self.robot.x+self.robot.w/2;cy=self.robot.y+self.robot.h/2
        dx = (event.x_root-self.win.winfo_x()-cx)/max(23*self.scale,self.robot.w*.45)
        dy = (event.y_root-self.win.winfo_y()-cy)/max(17*self.scale,self.robot.h*.5)
        self.gaze=(max(-1., min(1.,dx)), max(-1., min(1.,dy)))

    def _down(self, event):
        center=self.win.winfo_x()+self.win.winfo_width()/2
        if self.expanded and self.send_circle in self.canvas.find_withtag('current'):
            return
        self.press=(event.x_root,event.y_root,center,self.area)
        self.drag_gesture=''

    def _drag(self, event):
        if not self.press:return
        x0,y0,center,_=self.press
        gesture=dock_gesture(event.x_root-x0,event.y_root-y0,self.expanded,round(10*self.scale))
        if not self.drag_gesture and gesture!='click':self.drag_gesture=gesture
        if self.drag_gesture=='move':
            self.area=self._monitor((event.x_root,event.y_root))
            left,_,right,_=self.area
            self.anchor=max(0.,min(1.,(center+event.x_root-x0-left)/(right-left)))
            self._geometry(self.expanded)
        elif self.drag_gesture in ('expand','collapse'):
            self._expand(self.drag_gesture=='expand')

    def _up(self, event):
        if not self.press:return
        x0,y0,_,_=self.press;self.press=None
        gesture=self.drag_gesture or dock_gesture(event.x_root-x0,event.y_root-y0,self.expanded,round(10*self.scale))
        if gesture=='move':
            self.app.s['dock_anchor']=self.anchor
            self.app.s['dock_monitor']=list(self.area)
            self.save(self.app.s)
        elif gesture=='click':self._expand(not self.expanded)
        else:self._expand(gesture=='expand')

    def _action(self, key):
        if key in self.pending:return
        if key=='cancel' and 'ask' in self.pending:
            self.request_id += 1
            self.pending.discard('ask')
            self._refresh_status()
        if key=='mic':
            self.app.s['listening']=not self.app.s.get('listening',True)
            self.save(self.app.s)
            if 'mic' in self.actions:self.actions['mic'](self.app.s['listening'])
            if not self.app.s['listening']:self.app.mouth.stop()
            self._refresh_status();return
        if key=='hide':
            self._expand(False,animate=False)
            self.actions[key]();return
        if key=='open':self._expand(False,animate=False)
        self.pending.add(key)
        def run():
            try:
                self.actions[key]()
                self.results.put((key,False))
            except Exception:
                log.exception('Top dock action failed: %s',key)
                self.results.put((key,True))
        threading.Thread(target=run,daemon=True,name=f'jarvis-dock-{key}').start()

    def _frame(self):
        import time
        if self.app.done:
            self.root.destroy();return
        now=time.monotonic()
        self.frame_job=None
        self._receive()
        while not self.results.empty():
            key,failed=self.results.get_nowait();self.pending.discard(key)
            if failed:self.notice='Não consegui concluir. Abra o Jarvis.';self.notice_until=now+4
        if self.notice and now>=self.notice_until:self.notice=''
        self.tick+=1
        self._pill_frame()
        if now>=self._next_hud_check:
            self._hud_visible=self.hud_visible()
            self._next_hud_check=now+.7
        visible=bool(self.app.s.get('widget',True) and not self._hud_visible)
        if visible!=self.shown:
            if not visible:self._expand(False,animate=False)
            (self.win.deiconify if visible else self.win.withdraw)();self.shown=visible
        view=(self.app.state,self.app.s.get('listening',True),self.notice,tuple(sorted(self.pending)))
        if view!=self.last_view and visible and self.expanded and not self.animating:
            # Update the status in place: don't destroy a focused/pressed button
            # whenever speech changes state.
            self._refresh_status()
        self.last_view=view
        delay=400
        if visible and self.robot and not self.animating:
            listening=bool(self.app.s.get('listening',True))
            pose,delay=self.robot_motion.step(now,"thinking" if "ask" in self.pending else self.app.state,self.gaze,self.app.s.get('dock_animations',True),listening,self.hover)
            self.robot.update(pose,listening)
            if self.hover and self.app.s.get('dock_animations',True):delay=min(delay,42)
        if self.app.pilot or 'ask' in self.pending:delay=min(delay,80)
        self.frame_job=self.root.after(delay,self._frame)

    def _refresh_status(self):
        if not self.expanded or self.entry is None:
            return
        listening = bool(self.app.s.get('listening', True))
        busy = 'ask' in self.pending
        self.mic_button.configure(image=self._icon('mic' if listening else 'muted'),
                                  text='Pausar microfone' if listening else 'Ativar microfone')
        self.send_button.configure(image=self._icon('cancel' if busy else 'send'),
                                   text='Cancelar atividade' if busy else 'Enviar',
                                   bg='#173245' if busy else self.CYAN,
                                   command=(lambda:self._action('cancel')) if busy else self._submit)
        self.canvas.itemconfigure(self.send_circle,fill='#173245' if busy else self.CYAN)
        status, color = dock_status(self.app.state,listening)
        hint = 'Pergunte ao Jarvis…' if self.app.state=='idle' and listening else status
        if self.pinned and hint=='Pergunte ao Jarvis…':
            hint = 'Jarvis  ·  Barra fixada'
        self.hint.configure(text=self.notice or ('Pensando…' if busy else hint),
                            fg='#ffb39b' if self.notice else '#92afc4')
        self._draft_changed()

    def run(self):
        self.root.mainloop()
