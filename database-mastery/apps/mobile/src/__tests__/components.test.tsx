import { fireEvent, render, screen } from '@testing-library/react-native';

import { DataTable } from '../components/DataTable';
import { SqlEditor } from '../features/lab/SqlEditor';

describe('DataTable', () => {
  it('renders real rows and reports taps on columns and rows', async () => {
    const onCol = jest.fn();
    const onRow = jest.fn();
    await render(<DataTable columns={['id', 'ciudad']} rows={[[1, 'Madrid'], [3, null]]} onTapColumn={onCol} onTapRow={onRow} animate={false} />);
    expect(screen.getByText('Madrid')).toBeTruthy();
    expect(screen.getByText('NULL')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('col-ciudad'));
    expect(onCol).toHaveBeenCalledWith('ciudad');
    await fireEvent.press(screen.getByTestId('row-1'));
    expect(onRow).toHaveBeenCalledWith([3, null], 1);
  });

  it('says so when a query returns no rows', async () => {
    await render(<DataTable columns={['id']} rows={[]} animate={false} />);
    expect(screen.getByText('La consulta no devolvió filas.')).toBeTruthy();
  });
});

describe('SqlEditor', () => {
  it('inserts keywords and quotes from the programmer key row', async () => {
    let value = 'SELECT nombre FROM clientes WHERE ciudad =';
    const onChange = jest.fn((v: string) => (value = v));
    const { rerender } = await render(<SqlEditor value={value} onChange={onChange} identifiers={['nombre']} />);
    await fireEvent(screen.getByLabelText('Editor SQL'), 'selectionChange', { nativeEvent: { selection: { start: value.length, end: value.length } } });
    await fireEvent.press(screen.getByLabelText("Insertar '"));
    expect(value).toBe("SELECT nombre FROM clientes WHERE ciudad = ''");
    await rerender(<SqlEditor value={value} onChange={onChange} identifiers={['nombre']} />);
    expect(screen.getByLabelText('Insertar nombre')).toBeTruthy();
  });
});
