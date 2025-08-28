import sys
import os
import h5py
import numpy as np
from PyQt5 import QtWidgets, QtCore
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

class HDF5Viewer(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HDF5 Viewer")
        self.setGeometry(100, 100, 800, 600)

        # Main widget and layout
        self.central_widget = QtWidgets.QWidget()
        self.setCentralWidget(self.central_widget)
        self.layout = QtWidgets.QVBoxLayout(self.central_widget)

        # File path and current group
        self.file_path = None
        self.current_group = None

        # Back button
        self.back_button = QtWidgets.QPushButton("Back")
        self.back_button.clicked.connect(self.go_back)
        self.back_button.setEnabled(False) # initially disabled
        self.layout.addWidget(self.back_button)

        # Tree view
        self.tree_widget = QtWidgets.QTreeWidget()
        self.tree_widget.setHeaderLabels(["Name", "Type", "Shape"])
        # Set the default widths for the columns
        self.tree_widget.setColumnWidth(0, 300)  # Name column
        self.tree_widget.setColumnWidth(1, 100)  # Type column
        self.tree_widget.setColumnWidth(2, 100)  # Shape column
        self.tree_widget.itemDoubleClicked.connect(self.handle_double_click)
        self.layout.addWidget(self.tree_widget)

        # Status bar
        self.statusBar()

        # Menu bar
        self.create_menu_bar()

        self.plot_window = None  # Store the plot window
        self.dataset_viewer = None  # Store the dataset viewer

    def create_menu_bar(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")
        import_action = QtWidgets.QAction("Import HDF5 File...", self)
        import_action.triggered.connect(self.import_file)
        file_menu.addAction(import_action)

        # Plot menu
        plot_menu = menubar.addMenu("Plot")
        plot_action = QtWidgets.QAction("Plot Selected Dataset", self)
        plot_action.triggered.connect(self.plot_selected_dataset)
        plot_menu.addAction(plot_action)

    def import_file(self):
        # Open a file dialog to select an HDF5 file
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open HDF5 File", "", "HDF5 Files (*.h5 *.hdf5)")
        if file_path:
            self.file_path = file_path
            self.statusBar().showMessage(f"Opening file: {self.file_path}")
            self.load_hdf5_data()

    def load_hdf5_data(self):
        # Clear previous data
        self.tree_widget.clear()
        self.back_button.setEnabled(False)
        self.current_group = None

        try:
            with h5py.File(self.file_path, 'r') as f:
                self.populate_tree(f, self.tree_widget.invisibleRootItem())
                self.current_group = f['/']
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Could not open HDF5 file: {e}")

    def populate_tree(self, group, parent_item):
        # Recursively populate the tree widget with group members
        for name, item in group.items():
            child_item = QtWidgets.QTreeWidgetItem(parent_item)
            child_item.setText(0, name)

            if isinstance(item, h5py.Group):
                child_item.setText(1, "Group")
                self.populate_tree(item, child_item)
            elif isinstance(item, h5py.Dataset):
                child_item.setText(1, "Dataset")
                if item.shape == ():
                    child_item.setText(2, str(item[()]))  # Display scalar value
                else:
                    child_item.setText(2, str(item.shape))

    def handle_double_click(self, item, column):
        path = self.get_path_from_item(item)
        if not path:
            return

        with h5py.File(self.file_path, 'r') as f:
            node = f[path]
            if isinstance(node, h5py.Group):
                self.current_group = node
                self.tree_widget.clear()
                self.populate_tree(node, self.tree_widget.invisibleRootItem())
                self.back_button.setEnabled(True)
            elif isinstance(node, h5py.Dataset):
                self.show_dataset(node)
                self.statusBar().showMessage(f"Dataset selected: {path}")

    def go_back(self):
        # Navigate one level up in the HDF5 hierarchy
        if self.current_group and self.current_group.name != '/':
            parent_path = '/'.join(self.current_group.name.split('/')[:-1])
            if parent_path == '': parent_path = '/'
            with h5py.File(self.file_path, 'r') as f:
                self.current_group = f[parent_path]
                self.tree_widget.clear()
                self.populate_tree(self.current_group, self.tree_widget.invisibleRootItem())

            if self.current_group.name == '/':
                self.back_button.setEnabled(False)
        else:
            self.back_button.setEnabled(False)

    def get_path_from_item(self, item):
        # Helper function to get the full HDF5 path from a QTreeWidget item
        path_parts = []
        current_item = item
        while current_item:
            path_parts.insert(0, current_item.text(0))
            current_item = current_item.parent()
        return '/' + '/'.join(path_parts) if path_parts else ''

    def show_dataset(self, dataset):
        # Display dataset contents in a new window
        if dataset.shape == ():  # Handle scalar datasets
            data = dataset[()]
        else:
            data = dataset[...]
        self.dataset_viewer = DatasetViewer(data)
        self.dataset_viewer.show()

    def plot_selected_dataset(self):
        selected_items = self.tree_widget.selectedItems()
        if not selected_items:
            QtWidgets.QMessageBox.warning(self, "No Selection", "Please select a dataset to plot.")
            return

        item = selected_items[0]
        path = self.get_path_from_item(item)
        
        with h5py.File(self.file_path, 'r') as f:
            dataset = f[path]
            if not isinstance(dataset, h5py.Dataset):
                QtWidgets.QMessageBox.warning(self, "Invalid Type", "The selected item is not a dataset.")
                return

            if len(dataset.shape) == 2:
                data = dataset[...]
                # Create the plot window and store it as an attribute
                self.plot_window = PlotWindow(data, os.path.basename(path), 'image')
                self.plot_window.show()
            else:
                QtWidgets.QMessageBox.warning(self, "Unsupported Plot", "Only 2D datasets can be plotted as images.")

class PlotWindow(QtWidgets.QWidget):
    def __init__(self, data, title, plot_type):
        super().__init__()
        self.setWindowTitle("Dataset Plot")
        self.setGeometry(200, 200, 600, 600)

        layout = QtWidgets.QVBoxLayout(self)
        self.figure = Figure()
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)
        self.plot(data, title, plot_type)

    def plot(self, data, title, plot_type):
        ax = self.figure.add_subplot(111)
        ax.set_title(title)
        im = ax.imshow(data, cmap='inferno', origin='upper')
        self.figure.colorbar(im, ax=ax, shrink=0.5, label='Intensity')
        self.canvas.draw()

class DatasetViewer(QtWidgets.QWidget):
    def __init__(self, data):
        super().__init__()
        self.setWindowTitle("Dataset Viewer")
        self.setGeometry(200, 200, 600, 400)
        
        layout = QtWidgets.QVBoxLayout(self)

        # Check if the data is a numpy array (from an HDF5 dataset)
        if isinstance(data, np.ndarray):
            if data.ndim == 2:
                # Display 2D arrays in a table
                self.table_widget = QtWidgets.QTableWidget()
                rows, cols = data.shape
                self.table_widget.setRowCount(rows)
                self.table_widget.setColumnCount(cols)

                for i in range(rows):
                    for j in range(cols):
                        item = QtWidgets.QTableWidgetItem(str(data[i, j]))
                        self.table_widget.setItem(i, j, item)
                layout.addWidget(self.table_widget)
            
            elif data.ndim == 1:
                # Display 1D arrays in a text edit field
                self.text_edit = QtWidgets.QTextEdit()
                self.text_edit.setReadOnly(True)
                self.text_edit.setText(str(data))
                layout.addWidget(self.text_edit)
                
            else:
                self.label = QtWidgets.QLabel(f"Cannot display datasets with {data.ndim} dimensions.")
                layout.addWidget(self.label)

        # Handle regular Python data types
        elif isinstance(data, (int, float, str, list)):
            self.text_edit = QtWidgets.QTextEdit()
            self.text_edit.setReadOnly(True)
            self.text_edit.setText(str(data))
            layout.addWidget(self.text_edit)

        # Handle unsupported data types
        else:
            self.label = QtWidgets.QLabel(f"Unsupported data type: {type(data)}")
            layout.addWidget(self.label)

if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    viewer = HDF5Viewer()
    viewer.show()
    sys.exit(app.exec_())