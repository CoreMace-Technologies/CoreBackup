"""
About page and legal notices.
"""
import platform

from PySide6.QtCore import qVersion
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QTabWidget, QTextBrowser, QLabel,
)

from pages import button, label, page_layout

OVERVIEW = """
<h3>What CoreBackup does</h3>
<p>CoreBackup is a utility from CoreMace Technologies, part of the CMT Utility Suite.</p>
<ul>
<li>Backs up your personal folders and any folder you add</li>
<li>Restores files and compares backups with the originals</li>
<li>Manages files with a built-in explorer and text editor</li>
<li>Formats secondary drives</li>
<li>Finds large and duplicate files</li>
</ul>
<h3>Your data</h3>
<p>This version works with files on your computer and attached or mapped drives. It
contains no feature that uploads your files, settings or logs to CoreMace
Technologies.</p>
"""

PROPRIETARY = """
<h3>Proprietary Software Notice</h3>
<p><b>{copyright}. All rights reserved.</b></p>
<p>CoreBackup, including its source code, compiled program, design, layout, text,
icons, logos and documentation, is the proprietary and confidential property of
CoreMace Technologies and is protected by copyright and other intellectual property
laws. The software is licensed to you, not sold.</p>

<h3>1. What you may not do</h3>
<p>Without prior written permission from CoreMace Technologies, you may not:</p>
<ul>
<li>copy, reproduce or duplicate the software or any part of its source code, except
as needed to install and run it and to keep a personal archival copy;</li>
<li>take, reuse or incorporate CoreMace code into another product, project or
service, whether free or paid;</li>
<li>modify, translate, adapt or create derivative works;</li>
<li>decompile, disassemble or reverse engineer the software, except where applicable
law or a third-party license gives you that right;</li>
<li>sell, rent, lease, lend, sublicense, publish or redistribute the software;</li>
<li>upload the source code to a public repository, file sharing site or code
sharing service;</li>
<li>use the source code to build or train a competing product, model or tool;</li>
<li>remove, hide or alter any copyright, trademark or ownership notice;</li>
<li>present the software, or work copied from it, as your own;</li>
<li>bypass or disable any licensing or protection measure.</li>
</ul>

<h3>2. Ownership</h3>
<p>CoreMace Technologies keeps all right, title and interest in the software and in
every copy of it. No rights are granted except those stated in writing. Feedback and
suggestions may be used by CoreMace Technologies without obligation to you.</p>

<h3>3. Names and logos</h3>
<p>CoreMace, CoreMace Technologies, CMT, CoreBackup and the related logos are marks
of CoreMace Technologies. You may not use them, or anything confusingly similar,
without written permission.</p>

<h3>4. Unauthorized use</h3>
<p>Any use that breaks these terms ends your permission to use the software. You must
then stop using it and delete your copies. Unauthorized copying or distribution may
lead to civil claims, including injunctions and damages, and in some cases criminal
penalties under applicable law.</p>

<h3>5. Third-party components</h3>
<p>Components made by others remain the property of their owners and are covered by
their own licenses. Nothing in this notice limits the rights those licenses give you.
See the Third-party tab.</p>
"""

DISCLAIMER = """
<h3>No warranty</h3>
<p>The software is provided "as is", without warranties of any kind, to the fullest
extent the law allows. CoreMace Technologies does not promise that it will be free of
errors or that every file can be recovered.</p>
<h3>Limitation of liability</h3>
<p>To the fullest extent the law allows, CoreMace Technologies is not liable for lost
data, lost profits or indirect damages arising from use of the software.</p>
<h3>Your responsibilities</h3>
<ul>
<li>Keep more than one copy of important files.</li>
<li>Verify your backups and test restoring them.</li>
<li>Check the selected drive carefully before formatting. Formatting erases it.</li>
<li>Only back up, copy or change files you have the right to use.</li>
</ul>
<p>Some places do not allow certain exclusions, so parts of this page may not apply
to you. Your legal rights as a consumer are not affected.</p>
"""

THIRD_PARTY = """
<h3>Third-party software</h3>
<p><b>Qt and PySide6</b> are provided by The Qt Company and contributors under the GNU
Lesser General Public License version 3 and other licenses. You may replace the Qt
libraries and exercise the other rights that license grants.
License: https://www.gnu.org/licenses/lgpl-3.0.html</p>
<p><b>Python</b> is provided by the Python Software Foundation under the PSF License.
https://docs.python.org/3/license.html</p>
<p><b>PyInstaller</b>, if used to package this program, is provided under the GPL with
an exception that permits distributing packaged applications.</p>
"""


class AboutPage(QWidget):
    def __init__(self, name, version, copyright_text, logo, mark):
        super().__init__()
        layout = page_layout(self, f"About {name}", "Product, ownership and legal notices.")

        head = QHBoxLayout()
        head.setSpacing(14)
        if logo:
            picture = QLabel()
            picture.setPixmap(logo)
            head.addWidget(picture)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(f"{name} {version}", "heading"))
        text.addWidget(label(copyright_text, "muted"))
        head.addLayout(text)
        head.addStretch()
        if mark:
            picture = QLabel()
            picture.setPixmap(mark)
            head.addWidget(picture)
        layout.addLayout(head)

        tabs = QTabWidget()
        for title, html in (("Overview", OVERVIEW),
                            ("Proprietary notice",
                             PROPRIETARY.format(copyright=copyright_text)),
                            ("Warranty and liability", DISCLAIMER),
                            ("Third-party", THIRD_PARTY)):
            page = QTextBrowser()
            page.setHtml(html)
            tabs.addTab(page, title)
        layout.addWidget(tabs, 1)

        self.system = (f"{name} {version}\n{platform.platform()}\n"
                       f"Python {platform.python_version()}, Qt {qVersion()}")
        row = QHBoxLayout()
        row.addWidget(label(self.system.replace("\n", "   |   "), "muted"), 1)
        row.addWidget(button("Copy system information",
                             lambda: QApplication.clipboard().setText(self.system)))
        layout.addLayout(row)
