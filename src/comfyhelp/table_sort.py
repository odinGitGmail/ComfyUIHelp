"""点表头排序。不开启 setSortingEnabled，避免填表或改单元格时行自己跳动。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

SORT_ROLE = Qt.ItemDataRole.UserRole + 8
_PROP_COL = "sort_col"
_PROP_ORDER = "sort_order"


class SortKeyItem(QTableWidgetItem):
    """勾选列按勾选状态排，设置了 SORT_ROLE 的列按那个值排。"""

    def __lt__(self, other) -> bool:
        if not isinstance(other, QTableWidgetItem):
            return True
        left = self.data(SORT_ROLE)
        right = other.data(SORT_ROLE)
        if left is not None and right is not None and type(left) is type(right):
            return left < right
        checkable = Qt.ItemFlag.ItemIsUserCheckable
        if (self.flags() & checkable) and (other.flags() & checkable) and not self.text() and not other.text():
            return self.checkState().value < other.checkState().value
        return self.text().casefold() < other.text().casefold()


def enable_header_sort(table: QTableWidget, after=None) -> None:
    header = table.horizontalHeader()
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    if table.property("header_sort"):
        return
    table.setProperty("header_sort", True)
    header.sectionClicked.connect(lambda column, target=table, done=after: _toggle_sort(target, column, done))


def resort_table(table: QTableWidget) -> None:
    column = table.property(_PROP_COL)
    order = table.property(_PROP_ORDER)
    if column is None or order is None:
        return
    table.blockSignals(True)
    table.sortItems(int(column), Qt.SortOrder(int(order)))
    table.blockSignals(False)


def _toggle_sort(table: QTableWidget, column: int, after) -> None:
    header: QHeaderView = table.horizontalHeader()
    used = bool(table.property("sort_clicked"))
    same = header.sortIndicatorSection() == column
    ascending = header.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder
    if not used or not same or not ascending:
        order = Qt.SortOrder.AscendingOrder
    else:
        order = Qt.SortOrder.DescendingOrder
    table.setProperty("sort_clicked", True)
    header.setSortIndicator(column, order)
    table.setProperty(_PROP_COL, column)
    table.setProperty(_PROP_ORDER, int(order.value))
    table.blockSignals(True)
    table.sortItems(column, order)
    table.blockSignals(False)
    if after is not None:
        after()
