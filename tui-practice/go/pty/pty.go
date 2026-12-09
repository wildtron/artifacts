// Package pty opens pseudo-terminals and starts programs on them. Go's standard library has no
// openpty(), so this is what it does under the hood: open /dev/ptmx, unlock, find the slave.
package pty

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
	"unsafe"
)

func ioctl(f *os.File, req uintptr, arg unsafe.Pointer) error {
	rc, err := f.SyscallConn()
	if err != nil {
		return err
	}
	var e error
	if err := rc.Control(func(fd uintptr) {
		if _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, fd, req, uintptr(arg)); errno != 0 {
			e = errno
		}
	}); err != nil {
		return err
	}
	return e
}

// SetSize tells the program on the other end how big its terminal is (it gets SIGWINCH).
func SetSize(master *os.File, rows, cols int) error {
	ws := [4]uint16{uint16(rows), uint16(cols), 0, 0}
	return ioctl(master, syscall.TIOCSWINSZ, unsafe.Pointer(&ws))
}

// Start runs argv with a new pseudo-terminal as its controlling terminal.
// You write the program's keyboard input to master, and read its screen output from it.
func Start(argv []string, env []string, rows, cols int) (master *os.File, cmd *exec.Cmd, err error) {
	master, err = os.OpenFile("/dev/ptmx", os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		return nil, nil, err
	}
	var unlock int32 // 0 means "unlock the slave"
	var n uint32
	if err = ioctl(master, syscall.TIOCSPTLCK, unsafe.Pointer(&unlock)); err == nil {
		err = ioctl(master, syscall.TIOCGPTN, unsafe.Pointer(&n))
	}
	if err != nil {
		master.Close()
		return nil, nil, err
	}
	slave, err := os.OpenFile(fmt.Sprintf("/dev/pts/%d", n), os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		master.Close()
		return nil, nil, err
	}
	defer slave.Close() // the child has its own copy; keeping ours would stop us seeing it exit
	_ = SetSize(master, rows, cols)
	cmd = exec.Command(argv[0], argv[1:]...)
	cmd.Env = env
	cmd.Stdin, cmd.Stdout, cmd.Stderr = slave, slave, slave
	// New session, and make the slave (the child's file descriptor 0) its controlling terminal.
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true, Ctty: 0}
	if err = cmd.Start(); err != nil {
		master.Close()
		return nil, nil, err
	}
	return master, cmd, nil
}
