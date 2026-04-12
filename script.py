import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import psycopg2
import os
from PIL import Image

# ================= НАСТРОЙКИ =================
DB_CONFIG = {
    "database": "postgres",
    "user": "postgres",
    "password": "postgres",
    "host": "localhost",
    "port": "5432"
}

IMAGE_DIR = "images"
if not os.path.exists(IMAGE_DIR):
    os.makedirs(IMAGE_DIR)

current_search = ""
current_sort = None
current_supplier = None

edit_window_open = False


def get_db_connection():
    try:
        return psycopg2.connect(**DB_CONFIG)
    except Exception as e:
        messagebox.showerror("Ошибка БД", str(e))
        return None


# ================= АВТОРИЗАЦИЯ =================
def create_login_window():
    win = tk.Tk()
    win.title("Авторизация")
    win.geometry("300x200")

    tk.Label(win, text="Логин").pack()
    login = tk.Entry(win)
    login.pack()

    tk.Label(win, text="Пароль").pack()
    password = tk.Entry(win, show="*")
    password.pack()

    def do_login():
        conn = get_db_connection()
        if not conn: return
        cur = conn.cursor()
        cur.execute("SELECT password, name, role_id FROM users WHERE login=%s", (login.get(),))
        user = cur.fetchone()
        conn.close()

        if user and user[0] == password.get():
            win.destroy()
            open_main_window(user[1], user[2])
        else:
            messagebox.showerror("Ошибка", "Неверный логин")

    tk.Button(win, text="Войти", command=do_login).pack(pady=10)
    tk.Button(win, text="Гость", command=lambda: [win.destroy(), open_main_window("Гость", 0)]).pack()

    win.mainloop()


# ================= ГЛАВНОЕ ОКНО =================
def open_main_window(user_name, role_id):
    main = tk.Tk()
    main.title("Каталог товаров")
    main.geometry("1200x700")

    top = tk.Frame(main)
    top.pack(fill="x")

    tk.Label(top, text=f"👤 {user_name}", font=("Arial", 12, "bold")).pack(side="right")

    def logout():
        main.destroy()
        create_login_window()

    tk.Button(top, text="Выйти", fg="white", bg="red", command=logout).pack(side="right", padx=5)

    ctrl = tk.Frame(main)
    ctrl.pack(fill="x", padx=10, pady=5)

    # ПОИСК
    tk.Label(ctrl, text="Поиск").pack(side="left")
    search_entry = tk.Entry(ctrl)
    search_entry.pack(side="left")

    def do_search():
        global current_search
        current_search = search_entry.get()
        load_products(tree)

    tk.Button(ctrl, text="🔍", command=do_search).pack(side="left")

    # ФИЛЬТР
    tk.Label(ctrl, text="Поставщик").pack(side="left", padx=5)
    supplier_var = tk.StringVar()
    supplier_combo = ttk.Combobox(ctrl, textvariable=supplier_var, width=20)
    supplier_combo.pack(side="left")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT supplier FROM supplier")
    suppliers = [row[0] for row in cur.fetchall()]
    conn.close()

    supplier_combo["values"] = ["Все поставщики"] + suppliers
    supplier_combo.current(0)

    def on_supplier(event):
        global current_supplier
        current_supplier = supplier_var.get()
        load_products(tree)

    supplier_combo.bind("<<ComboboxSelected>>", on_supplier)

    # СОРТИРОВКА
    if role_id in [1, 2]:
        tk.Button(ctrl, text="Кол-во ↑", command=lambda: set_sort("p.amount ASC", tree)).pack(side="left", padx=5)
        tk.Button(ctrl, text="Кол-во ↓", command=lambda: set_sort("p.amount DESC", tree)).pack(side="left")

    # КНОПКА ЗАКАЗЫ
    if role_id in [1, 2]:
        tk.Button(ctrl, text="📦 Заказы", command=lambda: open_orders_window(role_id)).pack(side="left", padx=10)

    # ТАБЛИЦА
    cols = ("picture", "product_id", "name", "category", "desc",
            "brand", "supplier", "price_old", "price_new",
            "unit", "amount", "discount")

    tree = ttk.Treeview(main, columns=cols, show="headings")

    headers = ["Фото", "ID", "Название", "Категория", "Описание",
               "Бренд", "Поставщик", "Старая цена",
               "Цена", "Ед.", "Кол-во", "Скидка"]

    for c, h in zip(cols, headers):
        tree.heading(c, text=h)
        tree.column(c, width=120, anchor="center")

    tree.pack(fill="both", expand=True)

    tree.tag_configure("high_discount", background="#2E8B57", foreground="white")
    tree.tag_configure("out_of_stock", background="#ADD8E6")

    # CRUD
    if role_id == 1:
        btns = tk.Frame(main)
        btns.pack()

        tk.Button(btns, text="➕", command=lambda: add_product(tree)).pack(side="left")
        tk.Button(btns, text="✏️", command=lambda: edit_product(tree)).pack(side="left")
        tk.Button(btns, text="❌", command=lambda: delete_product(tree)).pack(side="left")

    load_products(tree)
    main.mainloop()


# ================= ТОВАРЫ =================
def load_products(tree):
    tree.delete(*tree.get_children())

    conn = get_db_connection()
    cur = conn.cursor()

    query = """
    SELECT p.product_id, p.picture, p.name, c.category_name,
           p.description, b.brand_name, s.supplier,
           p.price, p.discount, p.amount, p.ed_izm
    FROM products p
    JOIN categories c ON p.category_id=c.category_id
    JOIN brands b ON p.brand_id=b.brand_id
    JOIN supplier s ON p.supplier_id=s.supplier_id
    WHERE 1=1
    """

    params = []

    if current_search:
        query += """ AND (
            p.name ILIKE %s OR
            c.category_name ILIKE %s OR
            b.brand_name ILIKE %s OR
            s.supplier ILIKE %s
        )"""
        pattern = f"%{current_search}%"
        params += [pattern]*4

    if current_supplier and current_supplier != "Все поставщики":
        query += " AND s.supplier=%s"
        params.append(current_supplier)

    if current_sort:
        query += f" ORDER BY {current_sort}"
    else:
        query += " ORDER BY p.product_id"

    cur.execute(query, params)

    for row in cur.fetchall():
        pid, pic, name, cat, desc, brand, supp, price, disc, amount, unit = row

        final = round(price * (1 - disc / 100), 2)

        tags = ()
        if disc > 15:
            tags = ("high_discount",)
        elif amount <= 0:
            tags = ("out_of_stock",)

        tree.insert("", "end", values=(
            pic, pid, name, cat, desc, brand, supp,
            f"{price} ₽", f"{final} ₽",
            unit, amount, f"{disc}%"
        ), tags=tags)

    conn.close()


# ================= CRUD ТОВАРОВ =================
def add_product(tree):
    product_form(tree)


def edit_product(tree):
    global edit_window_open
    if edit_window_open:
        messagebox.showwarning("Внимание", "Окно уже открыто")
        return

    sel = tree.selection()
    if not sel:
        messagebox.showwarning("Ошибка", "Выберите товар")
        return

    pid = tree.item(sel[0])["values"][1]
    product_form(tree, pid)


def delete_product(tree):
    sel = tree.selection()
    if not sel:
        messagebox.showwarning("Внимание", "Выберите товар")
        return

    pid = tree.item(sel[0])["values"][1]
    pic_path = tree.item(sel[0])["values"][0]

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT 1 FROM orderitems WHERE product_id=%s LIMIT 1", (pid,))
    if cur.fetchone():
        messagebox.showerror("Ошибка", "Товар есть в заказах")
        conn.close()
        return

    if messagebox.askyesno("Подтверждение", "Удалить товар?"):
        cur.execute("DELETE FROM products WHERE product_id=%s", (pid,))
        conn.commit()
        conn.close()

        if pic_path and os.path.exists(pic_path):
            try:
                os.remove(pic_path)
            except:
                pass

        load_products(tree)


# ================= ЗАКАЗЫ =================
def open_orders_window(role_id):
    win = tk.Toplevel()
    win.title("Заказы")
    win.geometry("900x500")

    cols = ("order_id", "status", "adress", "date", "delivery")
    tree = ttk.Treeview(win, columns=cols, show="headings")

    headers = ["ID", "Статус", "Адрес", "Дата", "Выдача"]

    for c, h in zip(cols, headers):
        tree.heading(c, text=h)
        tree.column(c, width=150)

    tree.pack(fill="both", expand=True)

    btns = tk.Frame(win)
    btns.pack()

    if role_id == 1:
        tk.Button(btns, text="➕", command=lambda: order_form(tree)).pack(side="left")
        tk.Button(btns, text="✏️", command=lambda: edit_order(tree)).pack(side="left")
        tk.Button(btns, text="❌", command=lambda: delete_order(tree)).pack(side="left")

    load_orders(tree)


def load_orders(tree):
    tree.delete(*tree.get_children())

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT o.order_id,
               s.status_name,
               p.adress,   -- ВАЖНО: берем текст адреса
               o.data,
               o.data_dostavki
        FROM orders o
        JOIN status_order s ON o.status_id = s.status_id
        JOIN punkt p ON o.adress = p.adress_id
        ORDER BY o.order_id
    """)

    for row in cur.fetchall():
        tree.insert("", "end", values=row)

    conn.close()


def order_form(tree, order_id=None):
    win = tk.Toplevel()
    win.title("Добавление / редактирование заказа")
    win.geometry("400x450")

    # ===== ЗАГРУЗКА СПРАВОЧНИКОВ =====
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT status_id, status_name FROM status_order")
    statuses = {name: sid for sid, name in cur.fetchall()}

    cur.execute("SELECT adress_id, adress FROM punkt")
    adresses = {addr: aid for aid, addr in cur.fetchall()}

    conn.close()

    # ===== ДАННЫЕ ДЛЯ РЕДАКТИРОВАНИЯ =====
    data = None
    if order_id:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT order_id, status_id, adress, data, data_dostavki
            FROM orders WHERE order_id=%s
        """, (order_id,))
        data = cur.fetchone()
        conn.close()

    # ===== ПОЛЯ =====

    tk.Label(win, text="ID заказа (артикул)").pack(pady=(10, 0))
    id_e = tk.Entry(win)
    id_e.pack()

    tk.Label(win, text="Статус заказа").pack(pady=(10, 0))
    status_var = tk.StringVar()
    status_combo = ttk.Combobox(win, textvariable=status_var, values=list(statuses.keys()))
    status_combo.pack()

    tk.Label(win, text="Адрес пункта выдачи").pack(pady=(10, 0))
    addr_var = tk.StringVar()
    addr_combo = ttk.Combobox(win, textvariable=addr_var, values=list(adresses.keys()))
    addr_combo.pack()

    tk.Label(win, text="Дата заказа (ГГГГ-ММ-ДД)").pack(pady=(10, 0))
    date_e = tk.Entry(win)
    date_e.pack()

    tk.Label(win, text="Дата выдачи (ГГГГ-ММ-ДД)").pack(pady=(10, 0))
    deliv_e = tk.Entry(win)
    deliv_e.pack()

    # ===== ЗАПОЛНЕНИЕ ПРИ РЕДАКТИРОВАНИИ =====
    if data:
        id_e.insert(0, data[0])
        id_e.config(state="readonly")

        # статус
        for name, sid in statuses.items():
            if sid == data[1]:
                status_var.set(name)

        # адрес
        for name, aid in adresses.items():
            if aid == data[2]:
                addr_var.set(name)

        date_e.insert(0, data[3])
        deliv_e.insert(0, data[4])

    # ===== СОХРАНЕНИЕ =====
    def save():
        try:
            conn = get_db_connection()
            cur = conn.cursor()

            if not status_var.get() or not addr_var.get():
                messagebox.showwarning("Ошибка", "Выберите статус и адрес")
                return

            if order_id:
                cur.execute("""
                    UPDATE orders
                    SET status_id=%s, adress=%s, data=%s, data_dostavki=%s
                    WHERE order_id=%s
                """, (
                    statuses[status_var.get()],
                    adresses[addr_var.get()],
                    date_e.get(),
                    deliv_e.get(),
                    order_id
                ))
            else:
                cur.execute("""
                    INSERT INTO orders(order_id, status_id, adress, data, data_dostavki)
                    VALUES (%s,%s,%s,%s,%s)
                """, (
                    id_e.get(),
                    statuses[status_var.get()],
                    adresses[addr_var.get()],
                    date_e.get(),
                    deliv_e.get()
                ))

            conn.commit()
            conn.close()

            load_orders(tree)
            win.destroy()

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    tk.Button(win, text="💾 Сохранить", command=save).pack(pady=20)


def edit_order(tree):
    sel = tree.selection()
    if not sel:
        messagebox.showwarning("Ошибка", "Выберите заказ")
        return

    oid = tree.item(sel[0])["values"][0]
    order_form(tree, oid)


def delete_order(tree):
    sel = tree.selection()
    if not sel:
        messagebox.showwarning("Ошибка", "Выберите заказ")
        return

    oid = tree.item(sel[0])["values"][0]

    if messagebox.askyesno("Удалить", "Удалить заказ?"):
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM orders WHERE order_id=%s", (oid,))
        conn.commit()
        conn.close()

        load_orders(tree)


# ================= СОРТИРОВКА =================
def set_sort(value, tree):
    global current_sort
    current_sort = value
    load_products(tree)


# ================= СТАРТ =================
if __name__ == "__main__":
    create_login_window()