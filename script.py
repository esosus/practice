import tkinter as tk
from tkinter import ttk, messagebox
import psycopg2
import os

# ================= НАСТРОЙКИ БД =================
DB_CONFIG = {
    "database": "postgres",
    "user": "postgres",
    "password": "postgres",
    "host": "localhost",
    "port": "5432"
}


def get_db_connection():
    try:
        return psycopg2.connect(**DB_CONFIG)
    except Exception as e:
        messagebox.showerror("Ошибка подключения", f"Не удалось подключиться к БД:\n{e}")
        return None


# ================= ОКНО АВТОРИЗАЦИИ =================
def create_login_window():
    win = tk.Tk()
    win.title("Авторизация")
    win.geometry("320x220")
    win.resizable(False, False)

    tk.Label(win, text="Логин:", font=("Arial", 10)).pack(pady=(20, 0))
    login_entry = tk.Entry(win, width=30)
    login_entry.pack(pady=5)

    tk.Label(win, text="Пароль:", font=("Arial", 10)).pack()
    pass_entry = tk.Entry(win, show="*", width=30)
    pass_entry.pack(pady=5)

    def do_login():
        login = login_entry.get().strip()
        password = pass_entry.get()

        if not login or not password:
            messagebox.showwarning("Внимание", "Заполните все поля!")
            return

        conn = get_db_connection()
        if not conn: return

        try:
            cur = conn.cursor()
            cur.execute('SELECT "password", "name", role_id FROM public.users WHERE login = %s', (login,))
            user = cur.fetchone()
            conn.close()

            if user and user[0] == password:
                win.destroy()
                open_main_window(user[1], user[2])  # Передаем ФИО и role_id
            else:
                messagebox.showerror("Ошибка", "Неверный логин или пароль!")
        except Exception as e:
            messagebox.showerror("Ошибка БД", str(e))

    def do_guest():
        win.destroy()
        open_main_window("Гость", 0)  # Гость: role_id = 0

    tk.Button(win, text="Войти", command=do_login, width=20).pack(pady=10)
    tk.Button(win, text="Войти как Гость", command=do_guest, width=20).pack()

    win.mainloop()


# ================= ГЛАВНОЕ ОКНО =================
def open_main_window(user_name, role_id):
    main = tk.Tk()
    main.title(f"Каталог товаров - {get_role_name(role_id)}")
    main.geometry("1200x700")

    # --- Верхняя панель ---
    top_frame = tk.Frame(main)
    top_frame.pack(fill="x", padx=10, pady=5)

    tk.Label(top_frame, text=f"👤 {user_name}", font=("Arial", 12, "bold"), fg="#333").pack(side="right")

    def logout():
        main.destroy()
        create_login_window()

    tk.Button(top_frame, text="🚪 Выход", command=logout, bg="#ff6b6b", fg="white").pack(side="right", padx=10)

    # --- Панель управления товарами ---
    product_ctrl_frame = tk.Frame(main)
    product_ctrl_frame.pack(fill="x", padx=10, pady=5)

    # Кнопки управления
    btn_search = tk.Button(product_ctrl_frame, text="🔍 Поиск")
    btn_sort = tk.Button(product_ctrl_frame, text="🔃 Сортировка")
    btn_filter = tk.Button(product_ctrl_frame, text="🔽 Фильтр")
    btn_add_product = tk.Button(product_ctrl_frame, text="➕ Добавить товар", state="disabled")
    btn_edit_product = tk.Button(product_ctrl_frame, text="✏️ Редактировать", state="disabled")
    btn_delete_product = tk.Button(product_ctrl_frame, text="❌ Удалить товар", state="disabled")

    # Разграничение прав для товаров
    if role_id == 1:  # Администратор - полный доступ
        btn_search.config(state="normal", command=lambda: search_products(tree))
        btn_sort.config(state="normal", command=lambda: sort_products(tree))
        btn_filter.config(state="normal", command=lambda: filter_products(tree))
        btn_add_product.config(state="normal", command=lambda: add_product(tree))
        btn_edit_product.config(state="normal", command=lambda: edit_product(tree))
        btn_delete_product.config(state="normal", command=lambda: delete_product(tree))

    elif role_id == 2:  # Менеджер - только просмотр с фильтрацией/сортировкой/поиском
        btn_search.config(state="normal", command=lambda: search_products(tree))
        btn_sort.config(state="normal", command=lambda: sort_products(tree))
        btn_filter.config(state="normal", command=lambda: filter_products(tree))

    elif role_id == 3:  # Авторизованный клиент - только просмотр
        btn_search.config(state="disabled")
        btn_sort.config(state="disabled")
        btn_filter.config(state="disabled")
        tk.Label(product_ctrl_frame, text="(Режим просмотра)", fg="gray").pack(side="left", padx=5)

    else:  # Гость (role_id = 0) - только просмотр
        btn_search.config(state="disabled")
        btn_sort.config(state="disabled")
        btn_filter.config(state="disabled")
        tk.Label(product_ctrl_frame, text="(Режим Гостя: только просмотр)", fg="gray").pack(side="left", padx=5)

    btn_search.pack(side="left", padx=2)
    btn_sort.pack(side="left", padx=2)
    btn_filter.pack(side="left", padx=2)
    btn_add_product.pack(side="left", padx=2)
    btn_edit_product.pack(side="left", padx=2)
    btn_delete_product.pack(side="left", padx=2)

    # --- Кнопка "Заказы" ---
    order_btn_frame = tk.Frame(main)
    order_btn_frame.pack(fill="x", padx=10, pady=5)

    btn_orders = tk.Button(order_btn_frame, text="📦 Заказы", state="disabled")
    if role_id in [1, 2]:  # Админ и менеджер могут просматривать заказы
        btn_orders.config(state="normal", command=lambda: open_orders_window(role_id))
    btn_orders.pack(side="left", padx=5)

    # --- Таблица товаров ---
    cols = ("picture", "product_id", "name", "category", "desc", "brand", "supplier", "price_old", "price_new", "unit",
            "amount", "discount")
    tree = ttk.Treeview(main, columns=cols, show="headings", height=18)

    headers = ["Фото", "ID", "Наименование", "Категория", "Описание", "Производитель", "Поставщик", "Старая цена",
               "Итоговая цена", "Ед. изм.", "Кол-во", "Скидка"]
    widths = [60, 50, 140, 110, 180, 120, 120, 90, 100, 60, 60, 70]

    for c, h, w in zip(cols, headers, widths):
        tree.heading(c, text=h)
        tree.column(c, width=w, anchor="center", minwidth=50)

    # Скрываем колонку ID для не-админов
    if role_id != 1:
        tree.column("product_id", width=0, stretch=False)

    tree.pack(fill="both", expand=True, padx=10, pady=5)

    tree.tag_configure("high_discount", background="#2E8B57", foreground="white")
    tree.tag_configure("out_of_stock", background="#ADD8E6", foreground="black")

    # --- Загрузка данных ---
    load_products(tree)

    main.mainloop()


def get_role_name(role_id):
    roles = {1: "Администратор", 2: "Менеджер", 3: "Авторизованный клиент", 0: "Гость"}
    return roles.get(role_id, "Неизвестно")


def load_products(tree, search_term=None, sort_by=None, filter_by=None):
    """Загружает товары в таблицу с возможностью поиска, сортировки и фильтрации"""
    conn = get_db_connection()
    if not conn: return

    try:
        cur = conn.cursor()

        # Базовый запрос
        query = """
                SELECT p.product_id, \
                       p.picture, \
                       p."name", \
                       c.category_name, \
                       p.description,
                       b.brand_name, \
                       s.supplier_id, \
                       p.price, \
                       p.discount, \
                       p.amount, \
                       p.ed_izm
                FROM public.products p
                         JOIN public.categories c ON p.category_id = c.category_id
                         JOIN public.brands b ON p.brand_id = b.brand_id
                         JOIN public.supplier s ON p.supplier_id = s.supplier_id \
                """

        params = []

        # Поиск
        if search_term:
            query += " WHERE p.name ILIKE %s OR c.category_name ILIKE %s OR b.brand_name ILIKE %s"
            search_pattern = f"%{search_term}%"
            params = [search_pattern, search_pattern, search_pattern]

        # Сортировка
        if sort_by:
            sort_mapping = {
                "name": "p.name",
                "price_asc": "p.price ASC",
                "price_desc": "p.price DESC",
                "discount": "p.discount DESC"
            }
            if sort_by in sort_mapping:
                query += f" ORDER BY {sort_mapping[sort_by]}"
            else:
                query += " ORDER BY p.product_id"
        else:
            query += " ORDER BY p.product_id"

        cur.execute(query, params)
        rows = cur.fetchall()
        conn.close()

        tree.delete(*tree.get_children())

        placeholder = "picture.png"
        if not os.path.exists(placeholder):
            placeholder = "[Нет фото]"

        for row in rows:
            product_id, pic, name, cat, desc, brand, supp, price, disc, amount, unit = row

            img_val = pic if pic else placeholder
            final_price = round(price * (1 - disc / 100.0), 2)
            old_price_val = f"{price} ₽" if disc > 0 else ""
            new_price_val = f"{final_price} ₽"

            tags = ()
            if disc > 15:
                tags = ("high_discount",)
            elif amount <= 0:
                tags = ("out_of_stock",)

            tree.insert("", "end", values=(
                img_val, product_id, name, cat, desc, brand, supp, old_price_val, new_price_val, unit, amount,
                f"{disc}%"
            ), tags=tags)

    except Exception as e:
        messagebox.showerror("Ошибка загрузки", f"Не удалось загрузить товары:\n{e}")


# Функции для работы с товарами
def search_products(tree):
    search_window = tk.Toplevel()
    search_window.title("Поиск товаров")
    search_window.geometry("300x100")

    tk.Label(search_window, text="Введите текст для поиска:").pack(pady=10)
    entry = tk.Entry(search_window, width=30)
    entry.pack(pady=5)

    def do_search():
        search_term = entry.get()
        search_window.destroy()
        load_products(tree, search_term=search_term)

    tk.Button(search_window, text="Искать", command=do_search).pack(pady=5)


def sort_products(tree):
    sort_window = tk.Toplevel()
    sort_window.title("Сортировка товаров")
    sort_window.geometry("250x200")

    tk.Label(sort_window, text="Выберите параметр сортировки:").pack(pady=10)

    sort_options = [
        ("По названию", "name"),
        ("По цене (возрастание)", "price_asc"),
        ("По цене (убывание)", "price_desc"),
        ("По скидке", "discount")
    ]

    for text, value in sort_options:
        tk.Button(sort_window, text=text, width=25,
                  command=lambda v=value: [sort_window.destroy(), load_products(tree, sort_by=v)]).pack(pady=3)


def filter_products(tree):
    filter_window = tk.Toplevel()
    filter_window.title("Фильтр товаров")
    filter_window.geometry("300x150")

    tk.Label(filter_window, text="Фильтр по категории (будет реализован)").pack(pady=10)
    tk.Label(filter_window, text="Функция в разработке").pack()
    tk.Button(filter_window, text="Закрыть", command=filter_window.destroy).pack(pady=10)


def add_product(tree):
    messagebox.showinfo("Добавление", "Функция добавления товара будет здесь реализована")


def edit_product(tree):
    selected = tree.selection()
    if not selected:
        messagebox.showwarning("Внимание", "Выберите товар для редактирования")
        return
    messagebox.showinfo("Редактирование", "Функция редактирования товара будет здесь реализована")


def delete_product(tree):
    selected = tree.selection()
    if not selected:
        messagebox.showwarning("Внимание", "Выберите товар для удаления")
        return

    if messagebox.askyesno("Подтверждение", "Вы уверены, что хотите удалить выбранный товар?"):
        messagebox.showinfo("Удаление", "Функция удаления товара будет здесь реализована")


# ================= ОКНО ЗАКАЗОВ =================
def open_orders_window(role_id):
    orders_win = tk.Toplevel()
    orders_win.title("Управление заказами")
    orders_win.geometry("900x500")

    tk.Label(orders_win, text=f"Заказы (Роль: {get_role_name(role_id)})", font=("Arial", 14)).pack(pady=10)

    # Таблица заказов
    cols = ("order_id", "data", "data_dostavki", "adress", "user_id", "code", "status")
    tree = ttk.Treeview(orders_win, columns=cols, show="headings", height=15)

    headers = ["ID заказа", "Дата", "Дата доставки", "Адрес", "User ID", "Код", "Статус"]
    widths = [70, 100, 100, 200, 70, 70, 100]

    for c, h, w in zip(cols, headers, widths):
        tree.heading(c, text=h)
        tree.column(c, width=w, anchor="center")

    tree.pack(fill="both", expand=True, padx=10, pady=5)

    # Кнопки CRUD для заказов
    ctrl_frame = tk.Frame(orders_win)
    ctrl_frame.pack(fill="x", padx=10, pady=5)

    btn_add_order = tk.Button(ctrl_frame, text="➕ Добавить заказ", state="disabled")
    btn_edit_order = tk.Button(ctrl_frame, text="✏️ Редактировать", state="disabled")
    btn_delete_order = tk.Button(ctrl_frame, text="❌ Удалить заказ", state="disabled")

    # Разграничение прав для заказов
    if role_id == 1:  # Только Администратор может управлять заказами
        btn_add_order.config(state="normal", command=lambda: add_order(tree))
        btn_edit_order.config(state="normal", command=lambda: edit_order(tree))
        btn_delete_order.config(state="normal", command=lambda: delete_order(tree))
    elif role_id == 2:  # Менеджер может только просматривать
        pass  # Все кнопки остаются disabled

    btn_add_order.pack(side="left", padx=5)
    btn_edit_order.pack(side="left", padx=5)
    btn_delete_order.pack(side="left", padx=5)

    # Загрузка заказов
    load_orders(tree)


def load_orders(tree):
    """Загружает заказы в таблицу"""
    conn = get_db_connection()
    if not conn: return

    try:
        cur = conn.cursor()
        cur.execute("""
                    SELECT o.order_id, o."data", o.data_dostavki, o.adress, o.user_id, o.code, so.status_name
                    FROM public.orders o
                             JOIN public.status_order so ON o.status_id = so.status_id
                    ORDER BY o.order_id
                    """)
        rows = cur.fetchall()
        conn.close()

        tree.delete(*tree.get_children())

        for row in rows:
            tree.insert("", "end", values=row)

    except Exception as e:
        messagebox.showerror("Ошибка загрузки", f"Не удалось загрузить заказы:\n{e}")


def add_order(tree):
    messagebox.showinfo("Добавление", "Функция добавления заказа будет здесь реализована")


def edit_order(tree):
    selected = tree.selection()
    if not selected:
        messagebox.showwarning("Внимание", "Выберите заказ для редактирования")
        return
    messagebox.showinfo("Редактирование", "Функция редактирования заказа будет здесь реализована")


def delete_order(tree):
    selected = tree.selection()
    if not selected:
        messagebox.showwarning("Внимание", "Выберите заказ для удаления")
        return

    if messagebox.askyesno("Подтверждение", "Вы уверены, что хотите удалить выбранный заказ?"):
        messagebox.showinfo("Удаление", "Функция удаления заказа будет здесь реализована")


if __name__ == "__main__":
    create_login_window()