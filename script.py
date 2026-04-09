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

    ctrl = tk.Frame(main)
    ctrl.pack(fill="x", padx=10, pady=5)

    # Кнопка выхода
    def logout():
        main.destroy()
        create_login_window()

    tk.Button(top, text="Выйти", fg="white", bg="red", command=logout).pack(side="right", padx=5)
    # Поиск
    tk.Label(ctrl, text="Поиск").pack(side="left")
    search_entry = tk.Entry(ctrl)
    search_entry.pack(side="left")

    def do_search():
        global current_search
        current_search = search_entry.get()
        load_products(tree)

    tk.Button(ctrl, text="🔍", command=do_search).pack(side="left")

    # Фильтр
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

    # Сортировка
    if role_id in [1, 2]:
        tk.Button(ctrl, text="Кол-во ↑", command=lambda: set_sort("p.amount ASC", tree)).pack(side="left", padx=5)
        tk.Button(ctrl, text="Кол-во ↓", command=lambda: set_sort("p.amount DESC", tree)).pack(side="left")

    # Таблица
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


# ================= ЗАГРУЗКА =================
def load_products(tree):
    tree.delete(*tree.get_children())

    conn = get_db_connection()
    if not conn: return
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


# ================= ADD =================
def add_product(tree):
    product_form(tree)


# ================= EDIT =================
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


# ================= ФОРМА =================
def product_form(tree, product_id=None):
    global edit_window_open
    edit_window_open = True

    win = tk.Toplevel()
    win.geometry("400x650")

    image_path = None

    # загрузка данных если редактирование
    if product_id:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
        SELECT name, description, price, amount, discount,
               category_id, brand_id, supplier_id, ed_izm, picture
        FROM products WHERE product_id=%s
        """, (product_id,))
        data = cur.fetchone()
        conn.close()
    else:
        data = None

    def on_close():
        global edit_window_open
        edit_window_open = False
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", on_close)

    # --- поля ---
    tk.Label(win, text="Артикул").pack()
    id_e = tk.Entry(win)
    id_e.pack()

    if product_id:
        id_e.insert(0, product_id)
        id_e.config(state="readonly")

    tk.Label(win, text="Название").pack()
    name_e = tk.Entry(win)
    name_e.pack()

    tk.Label(win, text="Описание").pack()
    desc_e = tk.Entry(win)
    desc_e.pack()

    tk.Label(win, text="Цена").pack()
    price_e = tk.Entry(win)
    price_e.pack()

    tk.Label(win, text="Количество").pack()
    amount_e = tk.Entry(win)
    amount_e.pack()

    tk.Label(win, text="Скидка").pack()
    disc_e = tk.Entry(win)
    disc_e.pack()

    tk.Label(win, text="Ед. изм.").pack()
    unit_e = tk.Entry(win)
    unit_e.insert(0, "шт.")
    unit_e.pack()

    # загрузка справочников
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT category_id, category_name FROM categories")
    categories = {name: cid for cid, name in cur.fetchall()}

    cur.execute("SELECT brand_id, brand_name FROM brands")
    brands = {name: bid for bid, name in cur.fetchall()}

    cur.execute("SELECT supplier_id, supplier FROM supplier")
    suppliers = {name: sid for sid, name in cur.fetchall()}

    conn.close()

    tk.Label(win, text="Категория").pack()
    cat_var = tk.StringVar()
    cat_combo = ttk.Combobox(win, textvariable=cat_var, values=list(categories.keys()))
    cat_combo.pack()

    tk.Label(win, text="Бренд").pack()
    brand_var = tk.StringVar()
    brand_combo = ttk.Combobox(win, textvariable=brand_var, values=list(brands.keys()))
    brand_combo.pack()

    tk.Label(win, text="Поставщик").pack()
    supp_var = tk.StringVar()
    supp_combo = ttk.Combobox(win, textvariable=supp_var, values=list(suppliers.keys()))
    supp_combo.pack()

    # заполнение при редактировании
    if data:
        name_e.insert(0, data[0])
        desc_e.insert(0, data[1])
        price_e.insert(0, data[2])
        amount_e.insert(0, data[3])
        disc_e.insert(0, data[4])
        unit_e.delete(0, tk.END)
        unit_e.insert(0, data[8])

        for k, v in categories.items():
            if v == data[5]:
                cat_var.set(k)
        for k, v in brands.items():
            if v == data[6]:
                brand_var.set(k)
        for k, v in suppliers.items():
            if v == data[7]:
                supp_var.set(k)

        image_path = data[9]

    # изображение
    def load_image():
        nonlocal image_path
        file = filedialog.askopenfilename(filetypes=[("Image", "*.png *.jpg *.jpeg")])
        if not file:
            return
        img = Image.open(file)
        img = img.resize((300, 200))
        path = os.path.join(IMAGE_DIR, os.path.basename(file))
        img.save(path)
        image_path = path

    tk.Button(win, text="📷 Фото", command=load_image).pack(pady=5)

    def save():
        try:
            conn = get_db_connection()
            cur = conn.cursor()

            if product_id:
                cur.execute("""
                UPDATE products SET name=%s, description=%s, price=%s,
                amount=%s, discount=%s, category_id=%s,
                brand_id=%s, supplier_id=%s, ed_izm=%s, picture=%s
                WHERE product_id=%s
                """, (
                    name_e.get(), desc_e.get(), float(price_e.get()),
                    int(amount_e.get()), float(disc_e.get()),
                    categories[cat_var.get()],
                    brands[brand_var.get()],
                    suppliers[supp_var.get()],
                    unit_e.get(), image_path, product_id
                ))
            else:
                cur.execute("""
                INSERT INTO products(
                product_id,name,description,price,amount,discount,
                category_id,brand_id,supplier_id,ed_izm,picture)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (
                    id_e.get(), name_e.get(), desc_e.get(),
                    float(price_e.get()), int(amount_e.get()),
                    float(disc_e.get()),
                    categories[cat_var.get()],
                    brands[brand_var.get()],
                    suppliers[supp_var.get()],
                    unit_e.get(), image_path
                ))

            conn.commit()
            conn.close()

            load_products(tree)
            on_close()

        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    tk.Button(win, text="Сохранить", command=save).pack(pady=10)


# ================= DELETE =================
def delete_product(tree):
    sel = tree.selection()
    if not sel:
        messagebox.showwarning("Внимание", "Выберите товар для удаления")
        return

    pid = tree.item(sel[0])["values"][1]  # Артикул товара
    pic_path = tree.item(sel[0])["values"][0]  # Путь к изображению

    conn = get_db_connection()
    if not conn:
        return
    cur = conn.cursor()

    try:
        # Проверяем, есть ли товар в каких-либо заказах
        cur.execute("SELECT 1 FROM orderitems WHERE product_id=%s LIMIT 1", (pid,))
        if cur.fetchone():
            messagebox.showerror("Ошибка", "Нельзя удалить товар, который есть в заказах")
            conn.close()
            return

        if messagebox.askyesno("Подтверждение", "Вы уверены, что хотите удалить выбранный товар?"):
            # Удаляем товар
            cur.execute("DELETE FROM products WHERE product_id=%s", (pid,))
            conn.commit()

            # Удаляем изображение с диска, если оно существует
            if pic_path and os.path.exists(pic_path):
                try:
                    os.remove(pic_path)
                except:
                    pass

            # Обновляем таблицу на экране
            load_products(tree)
    except Exception as e:
        messagebox.showerror("Ошибка удаления", str(e))
    finally:
        conn.close()
# ================= SORT =================
def set_sort(value, tree):
    global current_sort
    current_sort = value
    load_products(tree)


# ================= СТАРТ =================
if __name__ == "__main__":
    create_login_window()