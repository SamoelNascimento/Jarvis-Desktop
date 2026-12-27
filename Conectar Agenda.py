# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""User-operated private Google Calendar setup. Never log the private feed URL."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
import httpx
import icalendar
from ultron.calendar_credentials import valid_url, save

root = tk.Tk()
root.title('Conectar Google Agenda ao Jarvis')
root.geometry('740x460')
root.minsize(680, 430)
events = queue.Queue()
frame = ttk.Frame(root, padding=22)
frame.pack(fill='both', expand=True)
ttk.Label(frame, text='Seus compromissos no resumo do Jarvis', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
ttk.Label(frame, text='No Google Agenda da sua conta:\nConfigurações → Configurações das minhas agendas → sua agenda\n→ Integrar agenda → Endereço secreto em formato iCal.\n\nCopie esse endereço e cole abaixo. Não torne sua agenda pública.\nO endereço ficará protegido pelo Windows; o acesso é somente de leitura.', wraplength=650).pack(anchor='w', pady=16)
ttk.Label(frame, text='Endereço secreto em formato iCal').pack(anchor='w')
entry = ttk.Entry(frame, show='●')
entry.pack(fill='x', pady=(6, 14))
status = tk.StringVar(value='Cole o endereço privado aqui, nunca no chat.')
ttk.Label(frame, textvariable=status, wraplength=650, foreground='#164a75').pack(anchor='w', pady=12)


def connect():
    url = entry.get().strip()
    if not valid_url(url):
        status.set('Use o endereço SECRETO iCal do Google. O link público e o código de incorporação não servem.')
        return
    button.configure(state='disabled')
    status.set('Verificando o acesso à sua agenda…')

    def work():
        try:
            response = httpx.get(url, timeout=20, follow_redirects=False)
            response.raise_for_status()
            calendar = icalendar.Calendar.from_ical(response.content)
            if calendar.name != 'VCALENDAR':
                raise ValueError('not a calendar')
            save(url)
            events.put(True)
        except Exception:
            events.put(False)
    threading.Thread(target=work, daemon=True).start()


def poll():
    try:
        success = events.get_nowait()
        if success:
            entry.delete(0, 'end')
            status.set('Conectado! Os próximos resumos incluirão os compromissos da sua agenda. Pode fechar esta janela.')
            button.configure(text='Conectado', state='disabled')
        else:
            status.set('Não foi possível acessar a agenda. Confira a internet e copie novamente o endereço secreto iCal.')
            button.configure(state='normal')
    except queue.Empty:
        pass
    root.after(150, poll)


button = ttk.Button(frame, text='Testar e conectar agenda', command=connect)
button.pack(anchor='e', pady=10, ipady=6)
root.after(150, poll)
entry.focus_set()
root.mainloop()
