function filter_reference(folder)
% Offline MATLAB reference. Columns are raw, moving, symmetric FFT, SG,
% median, and the original cycle-script FFT with its asymmetric indices.
paths=readlines(fullfile(folder,"paths.txt"),Encoding="UTF-8");
paths=paths(strlength(paths)>0);
file=fopen(fullfile(folder,"filters.bin"),'w','ieee-le');
closer=onCleanup(@() fclose(file));
for i=1:numel(paths)
    a=readmatrix(paths(i));
    x=a(:,1)*1e9;
    y=a(:,4);
    n=numel(y);
    z=fft(y);
    legacy=z;
    legacy(60:n-60)=0;
    original=real(ifft(legacy));
    [~,ix,w]=findpeaks(-original);
    peaks=x(ix(w>10));
    z(62:n-60)=0;
    pad=[repmat(y(1),5,1); y; repmat(y(end),5,1)];
    sg=sgolayfilt(pad,2,11);
    med=movmedian(pad,11);
    curves=[y,conv(pad,ones(11,1)/11,'valid'),real(ifft(z)),sg(6:end-5),med(6:end-5),original];
    fwrite(file,[i n numel(peaks)],'double');
    fwrite(file,curves,'double');
    fwrite(file,peaks,'double');
end
disp(version);
end
