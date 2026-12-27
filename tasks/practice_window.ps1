# A small window to practise on: what is entered is written to a file by Save, so it can be judged afterwards. Started by tasks/input_try.py.
param([string]$Out)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object Windows.Forms.Form -Property @{ Text = 'Practice window'; Width = 460; Height = 380; StartPosition = 'CenterScreen'; TopMost = $true }
function Put($type, $props) { $c = New-Object "Windows.Forms.$type" -Property $props; $f.Controls.Add($c); $c }
[void](Put 'Label' @{ Text = 'Guest name'; Left = 20; Top = 44; Width = 100 })
$name = Put 'TextBox' @{ Left = 130; Top = 40; Width = 280; AccessibleName = 'Guest name' }
[void](Put 'Label' @{ Text = 'Room'; Left = 20; Top = 84; Width = 100 })
$room = Put 'ListBox' @{ Left = 130; Top = 80; Width = 280; Height = 70; AccessibleName = 'Room' }
[void]$room.Items.AddRange(@('Garden', 'Lake', 'Tower', 'Cellar'))
$dog = Put 'CheckBox' @{ Text = 'Brings a dog'; Left = 130; Top = 160; Width = 200 }
[void](Put 'Label' @{ Text = 'Remarks'; Left = 20; Top = 194; Width = 100 })
$more = Put 'TextBox' @{ Left = 130; Top = 190; Width = 280; Height = 60; Multiline = $true; AccessibleName = 'Remarks' }
$save = Put 'Button' @{ Text = 'Save'; Left = 130; Top = 270; Width = 90 }
$red = Put 'Panel' @{ Left = 330; Top = 268; Width = 34; Height = 34; BackColor = [Drawing.Color]::Red }
$menu = New-Object Windows.Forms.MenuStrip; $file = $menu.Items.Add('File'); $clear = $file.DropDownItems.Add('Clear all'); $f.Controls.Add($menu); $f.MainMenuStrip = $menu
$script:hits = 0
$red.Add_Click({ $script:hits++ })
$clear.Add_Click({ $name.Text = ''; $more.Text = ''; $dog.Checked = $false; $room.ClearSelected() })
$save.Add_Click({
  @{ name = $name.Text; room = [string]$room.SelectedItem; dog = $dog.Checked; remarks = $more.Text; red = $script:hits } | ConvertTo-Json | Set-Content -Path $Out -Encoding UTF8
  $f.Text = 'Practice window - saved' })
[void]$f.ShowDialog()
